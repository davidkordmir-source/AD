// Only installations whose registry, version, marker, launcher, issuer, management
// script and owned entry points agree qualify. Never import a command from a backup.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace Studio {
    internal static partial class Platform {
        const string LegacyError="نصب قبلی کامل نیست یا فایل‌های آن تغییر کرده‌اند. ابتدا همان نسخه را با نصب‌کنندهٔ معتبر ترمیم کنید.";
        const string DifferentIssuer="صادرکنندهٔ این نصب‌کننده با برنامهٔ موجود متفاوت است. از نصب‌کنندهٔ همان صادرکننده استفاده کنید.";
        internal static string Issuer(string app) {
            byte[] data=Branding.Resource(Path.Combine(app,"FastViewshed.exe"),102);
            return Product.Hash(Branding.PublicOnly(data));
        }
        static bool Same(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
        static string RequireOldHome(string home,string suffix) {
            Product.Check((suffix=="370" || suffix=="371") && !String.IsNullOrWhiteSpace(home)
                && home.Length<=54 && Path.IsPathRooted(home) && !home.StartsWith(@"\\",StringComparison.Ordinal)
                && Same(home,Path.GetFullPath(home)) && Same(Path.GetFileName(home),"FVS"+suffix)
                && new DriveInfo(Path.GetPathRoot(home)).DriveType==DriveType.Fixed
                && home.IndexOfAny(new char[]{'%','!','\r','\n','"','&','|','^','<','>'})<0,
                LegacyError);
            Product.LocalOnly(home);
            return home;
        }
        internal static bool LegacyPresent() {
            foreach(string suffix in new[]{"371","370"})
                using(var key=Registry.CurrentUser.OpenSubKey(Uninstall+suffix))if(key!=null)return true;
            return false;
        }
        static readonly string[] OldFields={"InstallLocation","DisplayName","Publisher","DisplayVersion","DisplayIcon",
            "UninstallString","QuietUninstallString","NoModify","NoRepair","EstimatedSize",
            "DesktopFileSHA256","DesktopFileSlot","ManagedStart0","ManagedStart1"};
        static Dictionary<string,object> Original(string suffix) {
            using(var key=Registry.CurrentUser.OpenSubKey(Uninstall+suffix)) {
                if(key==null)return null;
                Product.Check(key.SubKeyCount==0 && key.ValueCount==OldFields.Length,LegacyError);
                var result=new Dictionary<string,object>();
                foreach(string name in OldFields) {
                    var value=key.GetValue(name,null,RegistryValueOptions.DoNotExpandEnvironmentNames);
                    Product.Check(value!=null,LegacyError);
                    result.Add(name,value);
                }
                return result;
            }
        }
        static string CheckLegacyFile(string path,int size) {
            Product.LocalOnly(path);
            var info=new FileInfo(path);
            Product.Check(info.Exists && info.Length>0 && info.Length<=size,LegacyError);
            return Product.Hash(path);
        }

        internal sealed class Previous {
            readonly string suffix,version,home,app,name,marker,link,restore,exe,held;
            readonly int slot;
            readonly bool first,second;
            readonly string digest;
            public readonly string Receipt;
            string Meta(string file){return Path.Combine(Receipt,file);}
            internal Previous(string number,string priorHome,string folder,string hash,int index,bool ownsApp,bool ownsRestore) {
                suffix=number;
                version=suffix=="371"?"3.7.1":"3.7.0";
                home=RequireOldHome(priorHome,number);
                app=Path.Combine(home,"App");
                Product.LocalOnly(app);
                name=Product.Name+" "+version;
                marker=".fvs"+suffix;
                slot=index;first=ownsApp;second=ownsRestore;digest=hash;
                Product.Check((slot==0 || slot==1) && Regex.IsMatch(hash,"^[a-f0-9]{64}$"),LegacyError);
                link=Path.Combine(Programs,name+".lnk");
                restore=Path.Combine(Programs,name+" - Restore.lnk");
                exe=Path.Combine(Desktop,name+(slot==1?" (App)":"")+".exe");
                Receipt=folder;
                string key=Path.GetFileName(folder);
                Product.Check(Regex.IsMatch(key,@"^From-\d{17}-[a-f0-9]{5}-"+number+"$"),LegacyError);
                held=Path.Combine(home,"Backups","U"+number+"-"+key.Substring(5,23));
                Product.LocalOnly(Receipt);
                Product.LocalOnly(held);
            }
            Dictionary<string,object> Values() {
                return new Dictionary<string,object>{
                    {"InstallLocation",app},{"DisplayName",name},{"Publisher","Fast Viewshed"},
                    {"DisplayVersion",version},{"DisplayIcon",Path.Combine(app,"FastViewshed.exe")},
                    {"UninstallString",Product.Quote(PowerShell)+" "+ShellArguments(app,"Uninstall")},
                    {"QuietUninstallString",Product.Quote(PowerShell)+" "+ShellArguments(app,"Uninstall")+" -Quiet"},
                    {"NoModify",1},{"NoRepair",1},{"EstimatedSize",2250000},
                    {"DesktopFileSHA256",digest},{"DesktopFileSlot",slot},{"ManagedStart0",first?1:0},{"ManagedStart1",second?1:0}
                };
            }
            void Matches(Dictionary<string,object> record) {
                Product.Check(record!=null,LegacyError);
                foreach(var item in Values())Product.Check(Same(Lookup(record,item.Key),Convert.ToString(item.Value)),LegacyError);
            }
            void CheckProgram(string dir,string issuer) {
                Product.LocalOnly(dir);
                Product.Check(Directory.Exists(dir) &&
                    Product.Utf8.GetString(Product.ReadSmall(Path.Combine(dir,marker+"-install"),128))==
                    "FastViewshed-Studio-Ultra|"+version+"|x64|v1",LegacyError);
                var oldExe=Path.Combine(dir,"FastViewshed.exe");
                Product.Check(CheckLegacyFile(oldExe,128*1024*1024)==digest &&
                    FileVersionInfo.GetVersionInfo(oldExe).ProductName==Product.Name &&
                    FileVersionInfo.GetVersionInfo(oldExe).FileVersion==version+".0",LegacyError);
                string manager=suffix=="371"?"d57eab763fed8b284c69abb415bf593c747cef9b3516ae8c412a9e3173aa5918":
                    "951422cb6778faca3de4b0a9cc4804498968f221584140dfd708ebbee487766c";
                Product.Check(CheckLegacyFile(Path.Combine(dir,"Manage.ps1"),32768)==manager,LegacyError);
                var files=Path.Combine(dir,marker+"-files");
                Product.LocalOnly(files);
                Product.Check(File.Exists(files) && new FileInfo(files).Length<16000000,LegacyError);
                var expected=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase){
                    {"FastViewshed.exe",digest},{"Manage.ps1",manager},
                    {"Maintenance.exe",CheckLegacyFile(Path.Combine(dir,"Maintenance.exe"),128*1024*1024)},
                    {"licensing.py",CheckLegacyFile(Path.Combine(dir,"licensing.py"),2097152)},
                    {"VERSION.txt",CheckLegacyFile(Path.Combine(dir,"VERSION.txt"),128)}};
                foreach(string row in File.ReadLines(files,Product.Utf8)) {
                    string value;
                    if(row.Length>65 && row[64]=='\t' && expected.TryGetValue(row.Substring(65),out value)){
                        Product.Check(row.Substring(0,64)==value,LegacyError);
                        expected.Remove(row.Substring(65));
                    }
                }
                Product.Check(expected.Count==0 && File.ReadAllText(Path.Combine(dir,"VERSION.txt")).Trim()==version,LegacyError);
                Product.Check(Issuer(dir)==issuer,DifferentIssuer);
            }
            public static Previous Examine(Store store,string number,string issuer,string transaction) {
                var old=Original(number);
                if(old==null)return null;
                var root=Path.GetDirectoryName(Lookup(old,"InstallLocation"));
                var batch=new Previous(number,root,Path.Combine(store.Backups,"From-"+transaction+"-"+number),
                      Lookup(old,"DesktopFileSHA256"),Convert.ToInt32(old["DesktopFileSlot"]),
                      Lookup(old,"ManagedStart0")=="1",Lookup(old,"ManagedStart1")=="1");
                batch.Matches(old);
                batch.CheckProgram(batch.app,issuer);
                Product.Check(!Directory.Exists(batch.held)&&!Directory.Exists(batch.Receipt),LegacyError);
                return batch;
            }
            static void MoveChecked(string source,string target,string hash) {
                Product.LocalOnly(source);Product.LocalOnly(target);
                Product.Check(!File.Exists(target) && !Directory.Exists(target) && Product.Hash(source)==hash,
                    "فایل موجود تغییر کرده است. برای حفظ اطلاعات، عملیات متوقف شد.");
                if(Same(Path.GetPathRoot(source),Path.GetPathRoot(target)))File.Move(source,target);
                else {
                    File.Copy(source,target,false);
                    try {
                        Product.Check(Product.Hash(target)==hash && Product.Hash(source)==hash,LegacyError);
                        File.Delete(source);
                    } catch {DiscardCopy(target,hash);throw;}
                }
                Product.Check(Product.Hash(target)==hash,LegacyError);
            }
            void RetireEntry(string path,string id,int kind) {
                if(!File.Exists(path))return;
                if(kind<0) {
                    if(!OurDesktop(path,slot,Values()))return; // An unrelated user replacement stays put.
                } else if(!Ours(path,app,kind))return;
                var hash=CheckLegacyFile(path,128*1024*1024);
                Product.WriteNew(Meta(id+".sha"),Product.Utf8.GetBytes(hash));
                MoveChecked(path,Meta(id+".saved"),hash);
            }
            public void Retire() {
                Matches(Original(suffix));
                Directory.CreateDirectory(Receipt);
                Product.WriteNew(Meta("pending"),Product.Utf8.GetBytes(String.Join("\n",
                    new[]{suffix,home,digest,slot.ToString(),first?"1":"0",second?"1":"0"})));
                RetireEntry(exe,"desktop",-1);
                if(first)RetireEntry(link,"start",0);
                if(second)RetireEntry(restore,"restore",1);
                Directory.CreateDirectory(Path.GetDirectoryName(held));
                Product.MoveFolder(app,held);
                Matches(Original(suffix));
                Registry.CurrentUser.DeleteSubKey(Uninstall+suffix,true);
            }
            public void Commit() { File.Move(Meta("pending"),Meta("complete")); }
            public static Previous Load(string path,string marker) {
                var fields=Product.Utf8.GetString(Product.ReadSmall(Path.Combine(path,marker),4096)).Split('\n');
                Product.Check(fields.Length==6 && (fields[4]=="0"||fields[4]=="1") && (fields[5]=="0"||fields[5]=="1"),LegacyError);
                return new Previous(fields[0],fields[1],path,fields[2],Int32.Parse(fields[3]),fields[4]=="1",fields[5]=="1");
            }
            string EntryHash(string id) {
                var actual=CheckLegacyFile(Meta(id+".saved"),128*1024*1024);
                Product.Check(actual==Product.Utf8.GetString(Product.ReadSmall(Meta(id+".sha"),64)),LegacyError);
                if(id=="desktop")Product.Check(actual==digest,LegacyError);
                return actual;
            }
            void CheckSlot(string path,string id) {
                if(!File.Exists(Meta(id+".saved")))return;
                EntryHash(id);
                Product.Check(!File.Exists(path) && !Directory.Exists(path),
                              "یک پروندهٔ دیگر در جای آیکون قبلی است. بازگردانی فایل‌های شما را جایگزین نمی‌کند.");
            }
            public void ValidateReturn(string issuer) {
                CheckProgram(Directory.Exists(held)?held:app,issuer);
                Product.Check(!Directory.Exists(held) || !Directory.Exists(app),LegacyError);
                var record=Original(suffix);
                if(record!=null)Matches(record);
                CheckSlot(exe,"desktop");
                CheckSlot(link,"start");
                CheckSlot(restore,"restore");
            }
            void ReturnEntry(string path,string id) {
                if(File.Exists(Meta(id+".saved")))MoveChecked(Meta(id+".saved"),path,EntryHash(id));
            }
            public void Restore(string issuer) {
                ValidateReturn(issuer);
                bool moved=false,created=false;
                var undo=new Stack<Action>();
                try {
                    if(Directory.Exists(held)) { Product.MoveFolder(held,app);moved=true; }
                    Action<string,string> recover=delegate(string path,string id) {
                        if(!File.Exists(Meta(id+".saved")))return;
                        var hash=EntryHash(id);
                        ReturnEntry(path,id);
                        undo.Push(delegate{MoveChecked(path,Meta(id+".saved"),hash);});
                    };
                    recover(exe,"desktop");
                    recover(link,"start");
                    recover(restore,"restore");
                    if(Original(suffix)==null) {
                        using(var key=Registry.CurrentUser.CreateSubKey(Uninstall+suffix)) {
                            Product.Check(key.ValueCount==0 && key.SubKeyCount==0,LegacyError);
                            created=true;
                            foreach(var item in Values())key.SetValue(item.Key,item.Value);
                        }
                    }
                    Matches(Original(suffix));
                    string marker=File.Exists(Meta("complete"))?"complete":"pending";
                    File.Move(Meta(marker),Meta("returned"));
                } catch {
                    if(created) {
                        using(var key=Registry.CurrentUser.OpenSubKey(Uninstall+suffix)) {
                            Product.Check(key!=null && key.SubKeyCount==0,LegacyError);
                            var values=Values();
                            foreach(string field in key.GetValueNames())
                                Product.Check(values.ContainsKey(field) &&
                                    Same(Convert.ToString(values[field]),Convert.ToString(key.GetValue(field))),LegacyError);
                        }
                        Registry.CurrentUser.DeleteSubKey(Uninstall+suffix,true);
                    }
                    while(undo.Count!=0)undo.Pop()();
                    if(moved)Product.MoveFolder(app,held);
                    throw;
                }
            }
        }

        internal static List<Previous> InspectPrevious(Store store,string staging) {
            var issuer=Issuer(staging);
            if(Directory.Exists(store.App)) {
                var actual=Path.Combine(store.App,"FastViewshed.exe");
                var registered=Current();
                string pinned=Lookup(registered,"PublicVerifierHash");
                if(pinned.Length==64)Product.Check(pinned==issuer,DifferentIssuer);
                else Product.Check(File.Exists(actual) && Issuer(store.App)==issuer,DifferentIssuer);
            }
            ShellFolders(Programs,Desktop);
            var rows=new List<Previous>();
            // All members of a single upgrade share a token. Reverse receipt order
            // restores the latest previous version first, even within one clock tick.
            string transaction=Product.Token();
            foreach(var version in new[]{"370","371"}) {
                var row=Previous.Examine(store,version,issuer,transaction);
                if(row!=null)rows.Add(row);
            }
            return rows;
        }
        internal static void RegisterUpgrade(string app,List<Previous> plans) {
            var started=new Stack<Previous>();
            var issuer=Issuer(app);
            bool published=false;
            var before=Current();
            try {
                foreach(var plan in plans){started.Push(plan);plan.Retire();}
                Register(app);
                published=true;
                foreach(var plan in plans)plan.Commit();
            } catch {
                if(published && before==null) Unregister(app);
                else if(published) WriteRecord(before);
                foreach(var plan in started) {
                    if(File.Exists(Path.Combine(plan.Receipt,"pending")) || File.Exists(Path.Combine(plan.Receipt,"complete")))
                        plan.Restore(issuer);
                }
                throw;
            }
        }
        internal static string[] Receipts(Store store) {
            Product.LocalOnly(store.Backups);
            if(!Directory.Exists(store.Backups))return new string[0];
            var names=Directory.GetDirectories(store.Backups,"From-*");
            Array.Sort(names,StringComparer.Ordinal);Array.Reverse(names);return names;
        }
        internal static void FinishPending(Store store,string staging) {
            foreach(var path in Receipts(store)) {
                Product.LocalOnly(path);
                if(!File.Exists(Path.Combine(path,"pending")))continue;
                var previous=Previous.Load(path,"pending");
                if(Store.Owned(store.App) && Current()!=null)previous.Commit();
                else previous.Restore(Issuer(staging));
            }
        }
        internal static Previous PriorUpgrade(Store store) {
            foreach(var path in Receipts(store)) {
                Product.LocalOnly(path);
                if(File.Exists(Path.Combine(path,"complete")))return Previous.Load(path,"complete");
            }
            return null;
        }
        internal static bool CanRestore(string root) {
            if(String.IsNullOrEmpty(root))return false;
            var store=new Store(root);
            return store.FindLatest()!=null || PriorUpgrade(store)!=null;
        }
        internal static string Rollback(Store store) {
            string snapshot=store.FindLatest();
            if(snapshot!=null) {
                Inventory.VerifyProgram(snapshot);
                Product.Check(Issuer(store.App)==Issuer(snapshot),DifferentIssuer);
                return store.Apply(snapshot,Initialize,Register);
            }
            var prior=PriorUpgrade(store);
            Product.Check(prior!=null,"نسخهٔ پشتیبان مناسبی برای بازگردانی پیدا نشد.");
            var issuer=Issuer(store.App);
            prior.ValidateReturn(issuer);
            Product.Check(Store.Owned(store.App),LegacyError);
            var saved=store.BackupPath("Return-");
            Product.MoveFolder(store.App,saved);
            try {
                Unregister(store.App);
                prior.Restore(issuer);
            } catch {
                Product.MoveFolder(saved,store.App);
                Register(store.App);
                throw;
            }
            return saved;
        }
    }
}
