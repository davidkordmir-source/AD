using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32;

namespace Studio371 {
    internal static class Platform {
        const string Uninstall = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra371";
        static string Programs { get { return Environment.GetFolderPath(Environment.SpecialFolder.Programs); } }
        static string Desktop { get { return Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory); } }
        static string PowerShell { get { return Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"); } }
        static string ShellArguments(string app, string action) {
            return "-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File " +
                Product.Quote(Path.Combine(app, "Manage.ps1")) + " -Action " + action;
        }
        public static void CheckNotRunning() {
            foreach (string name in new[] { "FastViewshed.Desktop.Running", "FastViewshed.Studio371.Running" }) {
                try {
                    using (var gate = Mutex.OpenExisting(name)) {
                        throw new InvalidOperationException("Close Fast Viewshed before continuing.");
                    }
                } catch (WaitHandleCannotBeOpenedException) {}
            }
        }
        static void Run(string app, string command) {
            var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"),
                    "/d /v:off /s /c \"" + command + "\"") {
                WorkingDirectory = app, UseShellExecute = false, CreateNoWindow = true
            };
            info.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
            info.EnvironmentVariables["PROJ_NETWORK"] = "OFF";
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("PYTHONPATH");
            using (var proc = Process.Start(info)) {
                proc.WaitForExit();
                Product.Check(proc.ExitCode == 0, "Offline validation failed. See the installation log in the retained program folder.");
            }
        }
        public static void Initialize(string app) {
            Run(app, @".\Install_Fast_Viewshed.bat --quiet");
            Run(app, @".\Check_Package.bat");
            Product.Check(File.Exists(Path.Combine(app, "runtime_offline", ".offline-ready.json")) &&
                          File.Exists(Path.Combine(app, "RUNTIME_READY.json")), "Offline runtime is not ready.");
        }

        static object Com(object obj, string property, BindingFlags flags, params object[] args) {
            return obj.GetType().InvokeMember(property, flags, null, obj, args);
        }
        static string Shortcut(string folder, string suffix) {
            return Path.Combine(folder, Product.Name + suffix + ".lnk");
        }
        static string[] Links(string programs) {
            return new[] { Shortcut(programs, ""), Shortcut(programs, " - Restore") };
        }
        static string Target(string app, int index) {
            return index == 1 ? PowerShell : Path.Combine(app, "FastViewshed.exe");
        }
        static bool Ours(string file, string app, int index) {
            if (!File.Exists(file) || Product.Reparse(file)) return false;
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            try {
                object link = Com(shell, "CreateShortcut", BindingFlags.InvokeMethod, file);
                try {
                    var path = Convert.ToString(Com(link, "TargetPath", BindingFlags.GetProperty));
                    var args = Convert.ToString(Com(link, "Arguments", BindingFlags.GetProperty));
                    return String.Equals(path, Target(app, index), StringComparison.OrdinalIgnoreCase) &&
                           args == (index == 1 ? ShellArguments(app, "Restore") : "");
                } finally { Marshal.FinalReleaseComObject(link); }
            } finally { Marshal.FinalReleaseComObject(shell); }
        }
        static void Link(string file, string app, int index) {
            if (File.Exists(file)) {
                Product.Check(Ours(file, app, index), "A different shortcut uses this name. It was not overwritten.");
                return;
            }
            Product.Check(!String.IsNullOrEmpty(Path.GetDirectoryName(file)), "Missing Windows shell folder.");
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            try {
                object link = Com(shell, "CreateShortcut", BindingFlags.InvokeMethod, file);
                try {
                    Com(link, "TargetPath", BindingFlags.SetProperty, Target(app, index));
                    if (index == 1) Com(link, "Arguments", BindingFlags.SetProperty, ShellArguments(app, "Restore"));
                    Com(link, "WorkingDirectory", BindingFlags.SetProperty, index == 1 ? Path.GetDirectoryName(app) : app);
                    Com(link, "IconLocation", BindingFlags.SetProperty, Path.Combine(app, "FastViewshed.exe") + ",0");
                    Com(link, "Save", BindingFlags.InvokeMethod);
                } finally { Marshal.FinalReleaseComObject(link); }
            } finally { Marshal.FinalReleaseComObject(shell); }
        }
        // The paths are derived from Windows known folders. A registration stores only
        // a slot and a digest, never a path supplied to a delete or launch operation.
        static string DesktopFile(string folder,int slot) {
            Product.Check(slot==0 || slot==1,"Unexpected desktop slot.");
            return Path.Combine(folder, Product.Name+(slot==1 ? " (App)" : "")+".exe");
        }
        static string Lookup(Dictionary<string,object> values,string key) {
            object item;
            return values!=null && values.TryGetValue(key,out item) ? Convert.ToString(item) : "";
        }
        static bool OurDesktop(string path,int slot,Dictionary<string,object> record) {
            string digest=Lookup(record,"DesktopFileSHA256");
            return Lookup(record,"DesktopFileSlot")==slot.ToString() && digest.Length==64 &&
                File.Exists(path) && !Product.Reparse(path) &&
                new FileInfo(path).Length<128*1024*1024 && Product.Hash(path)==digest &&
                FileVersionInfo.GetVersionInfo(path).ProductName=="Fast Viewshed Studio Ultra";
        }
        static string[] Fields = { "InstallLocation","DisplayName","Publisher","DisplayVersion","DisplayIcon",
           "UninstallString","QuietUninstallString","NoModify","NoRepair","EstimatedSize",
           "DesktopFileSHA256","DesktopFileSlot","ManagedStart0","ManagedStart1" };
        static Dictionary<string,object> Current() {
            using(var key=Registry.CurrentUser.OpenSubKey(Uninstall)) {
                if(key==null)return null;
                var prior=new Dictionary<string,object>();
                foreach(var name in Fields) {
                    var item=key.GetValue(name,null,RegistryValueOptions.DoNotExpandEnvironmentNames);
                    if(item!=null)prior.Add(name,item);
                }
                return prior;
            }
        }
        static void WriteRecord(Dictionary<string,object> next) {
            if(next==null) { Registry.CurrentUser.DeleteSubKey(Uninstall,false);return; }
            using(var key=Registry.CurrentUser.CreateSubKey(Uninstall)) {
                foreach(var name in Fields) {
                    object value;
                    if(next.TryGetValue(name,out value))key.SetValue(name,value);
                    else key.DeleteValue(name,false);
                }
            }
        }
        static void CheckRecord(string app,Dictionary<string,object> record) {
            Product.Check(record==null || String.Equals(Lookup(record,"InstallLocation"),app,
                StringComparison.OrdinalIgnoreCase),"Unrelated registration. No changes made.");
        }
        static void ShellFolders(string programs,string desktop) {
            Product.Check(!String.IsNullOrWhiteSpace(programs) && !String.IsNullOrWhiteSpace(desktop)
                && Path.IsPathRooted(programs) && Path.IsPathRooted(desktop),"Missing Windows shell folders.");
            Product.LocalOnly(programs);
            Product.LocalOnly(desktop);
            string start=Path.GetFullPath(programs).TrimEnd('\\')+"\\";
            string desk=Path.GetFullPath(desktop).TrimEnd('\\')+"\\";
            Product.Check(!start.StartsWith(desk,StringComparison.OrdinalIgnoreCase),
                "Windows Start and Desktop locations must be separate.");
        }
        internal static string ValidateRoot(string folder) {
            Product.Check(!String.IsNullOrWhiteSpace(folder) && Path.IsPathRooted(folder)
                && !folder.StartsWith(@"\\",StringComparison.Ordinal) && folder.Length<=54
                && folder.IndexOfAny(new char[]{'%','!','\r','\n','"','&','|','^','<','>'})<0,
                "یک مسیر کوتاه روی دیسک محلی انتخاب کنید. طول مسیر نهایی باید حداکثر ۵۴ نویسه باشد.");
            string full=Path.GetFullPath(folder);
            Product.Check(String.Equals(full,folder,StringComparison.OrdinalIgnoreCase) &&
                String.Equals(Path.GetFileName(full),"FVS371",StringComparison.OrdinalIgnoreCase)
                && new DriveInfo(Path.GetPathRoot(full)).DriveType==DriveType.Fixed && !File.Exists(full),
                "پوشهٔ نصب باید روی دیسک ثابت محلی و با نام FVS371 باشد.");
            Product.LocalOnly(full);
            return full;
        }
        internal static string RegisteredRoot(Dictionary<string,object> record) {
            if(record==null)return null;
            string app=Lookup(record,"InstallLocation");
            Product.Check(Lookup(record,"DisplayVersion")=="3.7.1" && Lookup(record,"DisplayName")==Product.Name &&
                !String.IsNullOrEmpty(app) && String.Equals(Path.GetFileName(app),"App",StringComparison.OrdinalIgnoreCase),
                "مشخصات ثبت ویندوز با این نسخه سازگار نیست. فایل‌ها تغییر نکردند.");
            string root=ValidateRoot(Path.GetDirectoryName(app));
            CheckRecord(Path.Combine(root,"App"),record);
            return root;
        }
        public static string ExistingRoot() { return RegisteredRoot(Current()); }
        public static string Under(string parent) {
            Product.Check(!String.IsNullOrWhiteSpace(parent) && Directory.Exists(parent),
                "یک پوشهٔ موجود را انتخاب کنید.");
            string clean=Path.GetFullPath(parent);
            if(!String.Equals(Path.GetPathRoot(clean),clean,StringComparison.OrdinalIgnoreCase))
                clean=clean.TrimEnd('\\');
            return ValidateRoot(String.Equals(Path.GetFileName(clean),"FVS371",StringComparison.OrdinalIgnoreCase)
                ? clean : Path.Combine(clean,"FVS371"));
        }
        internal static void Preflight(string home,string registered) {
            ValidateRoot(home);
            Product.Check(registered==null || String.Equals(registered,home,StringComparison.OrdinalIgnoreCase),
                "این نسخه قبلاً در مسیر دیگری نصب شده است. ابتدا محل ثبت‌شده را بررسی کنید.");
            if(!Directory.Exists(home))return;
            var app=Path.Combine(home,"App");
            Product.LocalOnly(app);
            if(Directory.Exists(app)) {
                Product.Check(Store.Owned(app),"در این محل فایل‌هایی متعلق به نصب دیگری وجود دارد.");
            } else {
                bool recovery=File.Exists(Path.Combine(home,".transaction"));
                foreach(string p in Directory.EnumerateFileSystemEntries(home)) {
                    var leaf=Path.GetFileName(p);
                    bool kept=leaf=="Backups" && Directory.Exists(p) && !Product.Reparse(p);
                    bool journal=recovery && (leaf==".transaction" || leaf==".lock");
                    Product.Check(kept||journal,"پوشهٔ مقصد خالی نیست. پوشهٔ دیگری انتخاب کنید.");
                }
            }
        }
        public static void Register(string app) {
            RegisterAt(app,Programs,Desktop,Current(),WriteRecord);
        }
        internal static void RegisterAt(string app,string programs,string desktop,
            Dictionary<string,object> prior, Action<Dictionary<string,object>> save) {
            CheckRecord(app,prior); ShellFolders(programs,desktop);
            Product.Check(Store.Owned(app),"Unrecognized program directory.");
            string source=Path.Combine(app,"FastViewshed.exe");
            Product.LocalOnly(source);
            string digest=Product.Hash(source);
            Product.Check(Inventory.Read(app)["FastViewshed.exe"]==digest,"Launcher differs from the installed inventory.");
            string[] files=Links(programs);
            var newlyCreated=new List<int>();
            int slot=-1;
            bool replacing=false;
            for(int i=0;i<2;i++) {
                var candidate=DesktopFile(desktop,i);
                if(OurDesktop(candidate,i,prior)) {slot=i;replacing=true;break;}
                if(slot<0 && !File.Exists(candidate) && !Directory.Exists(candidate))slot=i;
            }
            Product.Check(slot>=0,"Both desktop application names are occupied. Existing files were preserved.");
            Directory.CreateDirectory(desktop);
            string target=DesktopFile(desktop,slot);
            string stage=Path.Combine(desktop,".fvs-"+Guid.NewGuid().ToString("N")+".tmp");
            string hold=stage+".previous";
            bool published=false,writing=false,success=false;
            var values=new Dictionary<string,object> {
                {"InstallLocation",app},{"DisplayName",Product.Name},{"Publisher","Fast Viewshed"},
                {"DisplayVersion","3.7.1"},{"DisplayIcon",source},
                {"UninstallString",Product.Quote(PowerShell)+" "+ShellArguments(app,"Uninstall")},
                {"QuietUninstallString",Product.Quote(PowerShell)+" "+ShellArguments(app,"Uninstall")+" -Quiet"},
                {"NoModify",1},{"NoRepair",1},{"EstimatedSize",2250000},
                {"DesktopFileSHA256",digest},{"DesktopFileSlot",slot}
            };
            try {
                for(int i=0;i<files.Length;i++) {
                    bool make=!File.Exists(files[i]);
                    Link(files[i],app,i);
                    if(make)newlyCreated.Add(i);
                    values["ManagedStart"+i]=(make || Lookup(prior,"ManagedStart"+i)=="1")?1:0;
                }
                if(!replacing || Lookup(prior,"DesktopFileSHA256")!=digest) {
                    File.Copy(source,stage,false);
                    Product.Check(Product.Hash(stage)==digest,"Desktop copy failed verification.");
                    if(replacing) {
                        Product.Check(OurDesktop(target,slot,prior),"Desktop file was changed. It was preserved.");
                        File.Replace(stage,target,hold);
                    } else File.Move(stage,target);
                    published=true;
                    Product.Check(!replacing || Product.Hash(hold)==Lookup(prior,"DesktopFileSHA256"),
                                  "Desktop entry changed during installation.");
                }
                Product.Check(OurDesktop(target,slot,values),"Unable to verify the desktop executable.");
                writing=true;
                save(values);
                success=true;
            } finally {
                if(!success) {
                    if(published && OurDesktop(target,slot,values)) {
                        if(replacing && File.Exists(hold))File.Replace(hold,target,null);
                        else if(!replacing)File.Delete(target);
                    }
                    foreach(int i in newlyCreated)if(Ours(files[i],app,i))File.Delete(files[i]);
                    if(writing)save(prior);
                }
                DiscardCopy(stage,digest);
                if(success && replacing)DiscardCopy(hold,Lookup(prior,"DesktopFileSHA256"));
            }
        }
        static void DiscardCopy(string path,string digest) {
            try {
                if(File.Exists(path) && !Product.Reparse(path) && Product.Hash(path)==digest)File.Delete(path);
            } catch(IOException) {} catch(UnauthorizedAccessException) {}
        }
        public static void Unregister(string app) {
            UnregisterAt(app,Programs,Desktop,Current(),WriteRecord);
        }
        internal static void UnregisterAt(string app,string programs,string desktop,
            Dictionary<string,object> prior,Action<Dictionary<string,object>> save) {
            CheckRecord(app,prior); ShellFolders(programs,desktop);
            if(prior==null)return;
            var files=Links(programs);
            for(int i=0;i<files.Length;i++)
                if(Lookup(prior,"ManagedStart"+i)=="1" && Ours(files[i],app,i))File.Delete(files[i]);
            for(int i=0;i<2;i++) {
                string file=DesktopFile(desktop,i);
                if(!OurDesktop(file,i,prior))continue;
                string temp=Path.Combine(desktop,".fvs-"+Guid.NewGuid().ToString("N")+".retired");
                File.Move(file,temp);
                try {
                    Product.Check(OurDesktop(temp,i,prior),"The desktop file changed during removal.");
                    File.Delete(temp);
                } catch {
                    if(File.Exists(temp) && !File.Exists(file))File.Move(temp,file);
                    throw;
                }
            }
            save(null);
        }
        // Only published application modules. No settings, license state, customer
        // data, saved results, or owner material are scanned or copied.
        public static string SnapshotPrevious(Store store) {
            return SnapshotAt(store, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "FastViewshed"));
        }
        internal static string SnapshotAt(Store store, string prior) {
            if (!Directory.Exists(prior) || Product.Reparse(prior)) return null;
            var first = Path.Combine(prior, "FastViewshed_GUI.py");
            var second = Path.Combine(prior, "professional_ui.py");
            if (!File.Exists(first) || !File.Exists(second) || Product.Reparse(first) || Product.Reparse(second) ||
                new FileInfo(first).Length > 2097152 || new FileInfo(second).Length > 2097152) return null;
            byte[] a = Product.ReadSmall(first, 2097152);
            byte[] b = Product.ReadSmall(second, 2097152);
            if (NormalizedHash(a) != "29bf73451e771a9101ed8566795004de1bf939df3f0f71e01c8d0ce430c144bc" ||
                NormalizedHash(b) != "f86932970debd1a9fef1ea24c4288128d911bda8a2bec25e55ede46345dea573") return null;
            var backup = store.BackupPath("UI-3.6.15-");
            Directory.CreateDirectory(backup);
            Product.WriteNew(Path.Combine(backup, "FastViewshed_GUI.py"), a);
            Product.WriteNew(Path.Combine(backup, "professional_ui.py"), b);
            Product.Check(Product.Hash(Path.Combine(backup, "FastViewshed_GUI.py")) == Product.Hash(a) &&
                    Product.Hash(Path.Combine(backup, "professional_ui.py")) == Product.Hash(b), "Backup verification failed.");
            Product.WriteNew(Path.Combine(backup, "SHA256.txt"), Product.Utf8.GetBytes(
                Product.Hash(a) + "  FastViewshed_GUI.py\r\n" + Product.Hash(b) + "  professional_ui.py\r\n"));
            return backup;
        }
        static string NormalizedHash(byte[] source) {
            return Product.Hash(Product.Utf8.GetBytes(Product.Utf8.GetString(source).TrimStart('\ufeff').Replace("\r\n", "\n")));
        }
    }
}
