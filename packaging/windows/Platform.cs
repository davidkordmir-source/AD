using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using Microsoft.Win32;

namespace Studio {
    internal static partial class Platform {
        const string Uninstall = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra";
        static string Programs { get { return Environment.GetFolderPath(Environment.SpecialFolder.Programs); } }
        static string Desktop { get { return Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory); } }
        static string PowerShell { get { return Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"); } }
        static string ShellArguments(string app, string action) {
            return "-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File " +
                Product.Quote(Path.Combine(app, "Manage.ps1")) + " -Action " + action;
        }
        public static IDisposable InstallGate() {
            bool created;
            var gate=new Mutex(false,"FastViewshed.StudioUltra.Maintenance",out created);
            if(!created){gate.Dispose();throw new InvalidOperationException("نصب یا نگهداری دیگری در جریان است. کمی بعد دوباره تلاش کنید.");}
            return gate;
        }
        public static void CheckNotRunning() {
            foreach (string name in new[] { "FastViewshed.Desktop.Running", "FastViewshed.StudioUltra.Running", "FastViewshed.Studio370.Running", "FastViewshed.Studio371.Running" }) {
                try {
                    using (var gate = Mutex.OpenExisting(name)) {
                        throw new InvalidOperationException("برنامه و پنجره‌های قبلی آن را ببندید و دوباره تلاش کنید.");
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
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            info.EnvironmentVariables["PROJ_NETWORK"] = "OFF";
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("PYTHONPATH");
            using (var proc = Process.Start(info)) {
                proc.WaitForExit();
                Product.Check(proc.ExitCode == 0, command.Contains("Check_Package")
                    ? "بررسی نهایی فایل‌های برنامه کامل نشد. نسخهٔ معتبر نصب‌کننده را دوباره اجرا کنید."
                    : "آماده‌سازی آفلاین کامل نشد. فضای آزاد و دسترسی پوشه را بررسی و از بستهٔ معتبر دوباره نصب کنید.");
            }
        }
        public static void Initialize(string app) {
            Run(app, @".\Install_Fast_Viewshed.bat --quiet");
            Run(app, @".\Check_Package.bat");
            Product.Check(File.Exists(Path.Combine(app, "runtime_offline", ".offline-ready.json")) &&
                          File.Exists(Path.Combine(app, "RUNTIME_READY.json")), "محیط اجرای آفلاین آماده نشد. بسته و فضای دیسک را بررسی کنید.");
        }

        static string Shortcut(string folder, string suffix) {
            return Path.Combine(folder, Product.Name + suffix + ".lnk");
        }
        static string[] Links(string programs) {
            return new[] { Shortcut(programs, "") };
        }
        static string Target(string app, int index) {
            return index == 1 ? PowerShell : Path.Combine(app, "FastViewshed.exe");
        }
        static bool Ours(string file, string app, int index) {
            if (!File.Exists(file) || Product.Reparse(file)) return false;
            return ShellIdentity.Matches(file,Target(app,index),index==1?ShellArguments(app,"Restore"):"");
        }
        static void Link(string file, string app, int index) {
            if (File.Exists(file)) {
                Product.Check(Ours(file, app, index), "این نام در فهرست شروع به فایل دیگری تعلق دارد. فایل قبلی دست‌نخورده ماند.");
                return;
            }
            Product.Check(!String.IsNullOrEmpty(Path.GetDirectoryName(file)), "Missing Windows shell folder.");
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            ShellIdentity.CreateLink(file,Target(app,index),index==1?ShellArguments(app,"Restore"):"",
                index==1?Path.GetDirectoryName(app):app,Path.Combine(app,"FastViewshed.exe"));
        }
        // The paths are derived from Windows known folders. A registration stores only
        // a slot and a digest, never a path supplied to a delete or launch operation.
        static string DesktopFile(string folder,int slot) {
            Product.Check(slot==0,"Unexpected desktop registration.");
            return Path.Combine(folder, Product.Name+".exe");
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
           "DesktopFileSHA256","DesktopFileSlot","ManagedStart0","PublicVerifierHash" };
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
            if(next==null) {
                using(var existing=Registry.CurrentUser.OpenSubKey(Uninstall)) {
                    if(existing==null)return;
                    Product.Check(existing.SubKeyCount==0,"ورودی ویندوز شامل اطلاعات ناشناخته است.");
                    foreach(var field in existing.GetValueNames())
                        Product.Check(Array.IndexOf(Fields,field)>=0,"ورودی ویندوز متعلق به نصب دیگری است.");
                }
                Registry.CurrentUser.DeleteSubKey(Uninstall,false);return;
            }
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
                StringComparison.OrdinalIgnoreCase),"نشانی ثبت‌شده با نصب فعلی مطابقت ندارد. فایل‌ها تغییر نکردند.");
        }
        static void ShellFolders(string programs,string desktop) {
            Product.Check(!String.IsNullOrWhiteSpace(programs) && !String.IsNullOrWhiteSpace(desktop)
                && Path.IsPathRooted(programs) && Path.IsPathRooted(desktop),"پوشهٔ دسکتاپ یا منوی شروع در دسترس این حساب نیست.");
            Product.LocalOnly(programs);
            Product.LocalOnly(desktop);
            string start=Path.GetFullPath(programs).TrimEnd('\\')+"\\";
            string desk=Path.GetFullPath(desktop).TrimEnd('\\')+"\\";
            Product.Check(!start.StartsWith(desk,StringComparison.OrdinalIgnoreCase),
                "Windows Start and Desktop locations must be separate.");
        }
        // FullPayload verifies the current offline runtime. Its longest relative
        // file name is 161 chars and the rollback prefix adds 43. At 54 this
        // leaves the backup below MAX_PATH on default .NET Framework hosts.
        internal const int RootLimit=54;
        internal const string PathTooLong="مسیر نهایی با نام FVSStudio باید حداکثر ۵۴ نویسه باشد. یک پوشهٔ کوتاه‌تر انتخاب کنید.";
        internal const string InvalidFolder="مسیر کامل یک پوشهٔ محلی را وارد کنید. مسیر نسبی یا شبکه‌ای پذیرفته نمی‌شود.";
        internal const string UnsafeFolder="نام پوشه معتبر نیست یا نویسهٔ ویژه دارد. مسیر دیگری انتخاب کنید.";
        internal const string UnavailableDrive="یک درایو ثابت محلی و در دسترس انتخاب کنید.";
        internal const string OccupiedFolder="یک فایل در مسیر انتخابی وجود دارد. پوشهٔ دیگری انتخاب کنید.";
        // This preview parses Windows paths without probing a drive, network or
        // registry. Only a deliberate selection or submission may touch disk.
        internal static string Destination(string entry) {
            Product.Check(!String.IsNullOrWhiteSpace(entry),InvalidFolder);
            if(entry.Length>=2 && entry[0]=='"' && entry[entry.Length-1]=='"')
                entry=entry.Substring(1,entry.Length-2); // Explorer's Copy as path
            entry=entry.Replace('/','\\');
            Product.Check(entry.Length>=3 && ((entry[0]>='A' && entry[0]<='Z') ||
                (entry[0]>='a' && entry[0]<='z')) && entry[1]==':' && entry[2]=='\\' &&
                !entry.Contains(@"\\"),InvalidFolder);
            if(entry.Length>3 && entry.EndsWith("\\",StringComparison.Ordinal))
                entry=entry.Substring(0,entry.Length-1);
            // These names are passed through the existing offline BAT scripts.
            // Do not silently normalize traversal, device paths or shell tokens.
            Product.Check(entry.IndexOfAny(new char[]{'%','!','&','^'})<0,UnsafeFolder);
            string folder=entry.EndsWith("\\"+Product.HomeName,StringComparison.OrdinalIgnoreCase)
                ?entry:entry+(entry.Length==3?"":"\\")+Product.HomeName;
            Product.Check(folder.Length<=RootLimit,PathTooLong);
            try { Product.Relative(folder.Substring(3).Replace('\\','/')); }
            catch(InvalidDataException) { throw new InvalidDataException(UnsafeFolder); }
            return folder;
        }
        internal static string ValidateRoot(string folder) {
            string expected=Destination(folder);
            Product.Check(String.Equals(expected,folder,StringComparison.Ordinal) &&
                String.Equals(Path.GetFullPath(folder),folder,StringComparison.OrdinalIgnoreCase),InvalidFolder);
            string current=Path.GetPathRoot(folder);
            var drive=new DriveInfo(current);
            Product.Check(drive.DriveType==DriveType.Fixed && drive.IsReady,UnavailableDrive);
            // Inspect existing components from the drive down. A missing suffix
            // is valid and is created only by the normal locked installation.
            foreach(var part in folder.Substring(current.Length).Split('\\')) {
                current=Path.Combine(current,part);
                FileAttributes flags;
                try { flags=File.GetAttributes(current); }
                catch(DirectoryNotFoundException) { break; }
                catch(FileNotFoundException) { break; }
                Product.Check((flags & FileAttributes.ReparsePoint)==0,
                    "Links or junctions are not allowed in build or installation paths.");
                Product.Check((flags & FileAttributes.Directory)!=0,OccupiedFolder);
            }
            Product.LocalOnly(folder);
            return folder;
        }
        // 3.7.2 introduced the shared installation identity and backup marker.
        // Older version-specific entries still use the legacy migration checks.
        static bool SupportedVersion(string version) {
            return version==Product.Version || version=="3.7.4" || version=="3.7.3" || version=="3.7.2";
        }
        internal static string RegisteredRoot(Dictionary<string,object> record) {
            if(record==null)return null;
            string app=Lookup(record,"InstallLocation");
            Product.Check(SupportedVersion(Lookup(record,"DisplayVersion")) && Lookup(record,"DisplayName")==Product.Name &&
                !String.IsNullOrEmpty(app) && String.Equals(Path.GetFileName(app),"App",StringComparison.OrdinalIgnoreCase),
                "مشخصات ثبت ویندوز با این نسخه سازگار نیست. فایل‌ها تغییر نکردند.");
            string root=ValidateRoot(Path.GetDirectoryName(app));
            CheckRecord(Path.Combine(root,"App"),record);
            return root;
        }
        public static string ExistingRoot() { return RegisteredRoot(Current()); }
        internal static string ExistingRoot(out bool upgrade) {
            var record=Current();
            var home=RegisteredRoot(record);
            upgrade=home!=null && Lookup(record,"DisplayVersion")!=Product.Version;
            return home;
        }
        public static string Under(string parent) {
            return ValidateRoot(Destination(parent));
        }
        internal static void Preflight(string home,string registered) {
            ValidateRoot(home);
            Product.Check(registered==null || String.Equals(registered,home,StringComparison.OrdinalIgnoreCase),
                "این نسخه قبلاً در مسیر دیگری نصب شده است. ابتدا محل ثبت‌شده را بررسی کنید.");
            ShellFolders(Programs,Desktop);
            var entry=DesktopFile(Desktop,0);
            var link=Links(Programs)[0];
            var snapshot=Current();
            var app=Path.Combine(home,"App");
            Product.Check((!File.Exists(entry) && !Directory.Exists(entry)) || OurDesktop(entry,0,snapshot),
                "نام برنامه روی دسکتاپ به فایل دیگری تعلق دارد. ابتدا نام فایل دیگر را تغییر دهید.");
            Product.Check((!File.Exists(link) && !Directory.Exists(link)) ||
                (Lookup(snapshot,"ManagedStart0")=="1" && Ours(link,app,0)),
                "یک ورودی دیگر با همین نام در منوی شروع وجود دارد. فایل قبلی حفظ شد.");
            foreach(var version in new[]{"370","371"}) {
                var info=Original(version);
                if(info==null)continue;
                var legacy=RequireOldHome(Path.GetDirectoryName(Lookup(info,"InstallLocation")),version);
                Product.Check(!(home+"\\").StartsWith(legacy+"\\",StringComparison.OrdinalIgnoreCase) &&
                    !(legacy+"\\").StartsWith(home+"\\",StringComparison.OrdinalIgnoreCase),
                    "پوشهٔ جدید باید جدا از مسیر نصب قبلی باشد.");
            }
            if(!Directory.Exists(home))return;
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
            var inventory=Inventory.Read(app);
            Product.Check(inventory["FastViewshed.exe"]==digest,"Launcher differs from the installed inventory.");
            // Rollback runs under the newer maintenance helper. Restore the
            // verified backup's own display version so its launcher can start.
            var stamp=Product.ReadSmall(Path.Combine(app,"VERSION.txt"),32);
            string installedVersion=Product.Utf8.GetString(stamp).Trim();
            var metadata=FileVersionInfo.GetVersionInfo(source);
            Product.Check(inventory["VERSION.txt"]==Product.Hash(stamp) && SupportedVersion(installedVersion)
                && metadata.ProductName==Product.Name && metadata.FileVersion==installedVersion+".0",
                "The installed application version does not match its launcher.");
            string[] files=Links(programs);
            var newlyCreated=new List<int>();
            const int slot=0;
            string target=DesktopFile(desktop,slot);
            bool replacing=OurDesktop(target,slot,prior);
            Product.Check(replacing || (!File.Exists(target) && !Directory.Exists(target)),
                "نام برنامه روی دسکتاپ به فایل دیگری تعلق دارد. برای جلوگیری از ایجاد دو آیکون، ابتدا نام فایل دیگر را تغییر دهید.");
            Directory.CreateDirectory(desktop);
            string stage=Path.Combine(desktop,".fvs-"+Guid.NewGuid().ToString("N")+".tmp");
            string hold=stage+".previous";
            bool published=false,writing=false,success=false;
            var values=new Dictionary<string,object> {
                {"InstallLocation",app},{"DisplayName",Product.Name},{"Publisher",Product.Name},
                {"DisplayVersion",installedVersion},{"DisplayIcon",source},
                {"UninstallString",Product.Quote(PowerShell)+" "+ShellArguments(app,"Uninstall")},
                {"QuietUninstallString",Product.Quote(PowerShell)+" "+ShellArguments(app,"Uninstall")+" -Quiet"},
                {"NoModify",1},{"NoRepair",1},{"EstimatedSize",2250000},
                {"DesktopFileSHA256",digest},{"DesktopFileSlot",slot},{"PublicVerifierHash",Issuer(app)}
            };
            try {
                for(int i=0;i<files.Length;i++) {
                    bool make=!File.Exists(files[i]);
                    Product.Check(make || Lookup(prior,"ManagedStart"+i)=="1",
                        "ورودی منوی شروع به این نصب تعلق ندارد. فایل قبلی حفظ شد.");
                    Link(files[i],app,i);
                    if(make)newlyCreated.Add(i);
                    ShellIdentity.Assign(files[i]);
                    Product.Check(Ours(files[i],app,i),"مسیر شروع با نصب فعلی یکسان نیست. فایل‌های پیشین حفظ شدند.");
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
            // The desktop copy, Installed apps icon and Start link point at
            // the newly verified bytes only after registration has committed.
            ShellIdentity.NotifyItem(source);
            ShellIdentity.NotifyItem(target);
            foreach(var link in files)ShellIdentity.NotifyItem(link);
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
            var link=Links(programs)[0];
            var exe=DesktopFile(desktop,0);
            var tag="."+Guid.NewGuid().ToString("N")+".retired";
            string heldLink=link+tag, heldExe=exe+tag;
            string linkHash=null;bool stagedLink=false,stagedExe=false;
            try {
                if(Lookup(prior,"ManagedStart0")=="1" && Ours(link,app,0)) {
                    linkHash=Product.Hash(link);
                    File.Move(link,heldLink);stagedLink=true;
                    Product.Check(Product.Hash(heldLink)==linkHash,"ورودی منوی شروع تغییر کرده است.");
                }
                if(OurDesktop(exe,0,prior)) {
                    File.Move(exe,heldExe);stagedExe=true;
                    Product.Check(OurDesktop(heldExe,0,prior),"فایل دسکتاپ هنگام حذف تغییر کرد.");
                }
                save(null);
            } catch {
                if(stagedExe && File.Exists(heldExe) && !File.Exists(exe))File.Move(heldExe,exe);
                if(stagedLink && File.Exists(heldLink) && !File.Exists(link))File.Move(heldLink,link);
                throw;
            }
            if(stagedExe)DiscardCopy(heldExe,Lookup(prior,"DesktopFileSHA256"));
            if(stagedLink)DiscardCopy(heldLink,linkHash);
            if(stagedExe)ShellIdentity.NotifyItem(exe,true);
            if(stagedLink)ShellIdentity.NotifyItem(link,true);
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

namespace Studio {
    using System.Drawing;
    using System.Windows.Forms;

    // Shared by Setup and the separately compiled maintenance helper. Do not
    // show exception text from the OS, arbitrary file names or archive members.
    internal static class InstallDialog {
        internal static readonly Color Canvas=Color.FromArgb(23,28,35), Panel=Color.FromArgb(34,42,52),
            Ink=Color.FromArgb(243,246,250), Muted=Color.FromArgb(183,198,214),
            Primary=Color.FromArgb(8,121,110), Accent=Color.FromArgb(100,224,195),
            Alert=Color.FromArgb(255,170,152);

        static string T(string fa,string en) {return DisplayLanguage.Pick(fa,en);}
        internal static bool Confirm(Form owner,bool restore) {
            var action=restore?T("بازگردانی","Restore"):T("حذف برنامه","Uninstall");
            var message=restore?T("نسخهٔ پشتیبان قبلی بازیابی شود؟ پیش از بازگردانی از نصب فعلی هم پشتیبان گرفته می‌شود.",
                "Restore the previous backup? The current installation will also be backed up before the restore."):
                T("برنامه برای کاربر جاری حذف شود؟ مجوز، پرونده‌های کاربر و نسخه‌های قبلی حفظ می‌شوند.",
                "Uninstall Studio for this Windows account? Licenses, user files and previous versions will be kept.");
            return Show(owner,action,message,false,action);
        }
        internal static void Notify(Form owner,string message,bool error) {
            Show(owner,error?T("عملیات کامل نشد","Operation failed"):T("عملیات انجام شد","Complete"),message,error,null);
        }
        static bool Show(Form owner,string title,string message,bool error,string action) {
            bool en=DisplayLanguage.English;
            using(var normal=new Font("Segoe UI",11f))
            using(var bold=new Font("Segoe UI",14f,FontStyle.Bold))
            using(var form=new Form()) {
                form.Text=Product.Name;
                form.ShowInTaskbar=owner==null;
                form.Font=normal;
                form.Icon=Icon.ExtractAssociatedIcon(typeof(InstallDialog).Assembly.Location);
                form.StartPosition=owner==null?FormStartPosition.CenterScreen:FormStartPosition.CenterParent;
                form.FormBorderStyle=FormBorderStyle.FixedDialog;
                form.MinimizeBox=false;form.MaximizeBox=false;
                form.AutoScaleMode=AutoScaleMode.None;
                form.BackColor=Canvas;form.ForeColor=Ink;
                var direction=en?RightToLeft.No:RightToLeft.Yes;
                float scale;
                using(var g=form.CreateGraphics())scale=g.DpiX/96f;
                var area=Screen.FromControl(owner??form).WorkingArea;
                int width=Math.Min((int)(490*scale),area.Width-36);
                int height=Math.Min((int)(264*scale),area.Height-84);
                int pad=(int)(22*scale),bar=(int)(42*scale),gap=(int)(12*scale);
                int buttonWidth=Math.Min((width-2*pad-gap)/2,(int)(148*scale));
                form.ClientSize=new Size(width,height);
                var heading=new Label {Text=title,Font=bold,UseMnemonic=false,RightToLeft=direction,
                    ForeColor=error?Alert:Accent,TextAlign=ContentAlignment.MiddleLeft,
                    Bounds=new Rectangle(pad,gap,width-pad*2,bar)};
                var body=new TextBox {Text=message,Multiline=true,ReadOnly=true,TabIndex=2,
                    ScrollBars=ScrollBars.Vertical,BorderStyle=BorderStyle.None,RightToLeft=direction,
                    ForeColor=Ink,BackColor=Canvas,AccessibleName=title,
                    Bounds=new Rectangle(pad,bar+2*gap,width-pad*2,height-2*bar-3*gap-pad)};
                var dismiss=new Button {Text=action==null?T("بستن","Close"):T("انصراف","Cancel"),
                    ForeColor=Ink,BackColor=Panel,TabIndex=0,FlatStyle=FlatStyle.Flat,
                    Bounds=new Rectangle(en?width-pad-buttonWidth:pad,height-pad-bar,buttonWidth,bar),
                    DialogResult=DialogResult.Cancel};
                form.Controls.AddRange(new Control[]{heading,body,dismiss});
                if(action!=null) {
                    var confirm=new Button {Text=action,ForeColor=Color.White,BackColor=Primary,
                        FlatStyle=FlatStyle.Flat,TabIndex=1,DialogResult=DialogResult.OK,
                        Bounds=new Rectangle(en?pad:width-pad-buttonWidth,height-pad-bar,buttonWidth,bar)};
                    form.Controls.Add(confirm);
                }
                // Never default to restoring or uninstalling. Escape always cancels.
                form.CancelButton=dismiss;form.AcceptButton=dismiss;form.ActiveControl=dismiss;
                return (owner==null?form.ShowDialog():form.ShowDialog(owner))==DialogResult.OK;
            }
        }
        internal static string Problem(Exception error,bool en) {
            string s=error.Message??"";
            switch(s) {
                case "Windows x64 is required.":
                case "Windows 10 version 1809 or newer (x64) is required.":
                    return en?"Use 64-bit Windows 10 version 1809 or later.":"ویندوز ۱۰ نسخهٔ ۱۸۰۹ یا جدیدتر، ۶۴ بیتی، لازم است.";
                case "Valid options: --verify or --quiet.":
                    return en?s:"گزینه‌های مجاز ‎--verify و ‎--quiet هستند.";
                case "Choose Restore or Uninstall.":
                    return en?s:"بازگردانی یا حذف برنامه را انتخاب کنید.";
                case "Unsafe file name.":
                case "Choose a local disk.":
                case "Links or junctions are not allowed in build or installation paths.":
                case "Refusing to modify a junction.":
                case "Link found in program files. Nothing removed.":
                    return en?"Choose a local path without links or junctions.":"یک مسیر محلی بدون پیوند یا اتصال پوشه انتخاب کنید.";
                case "Missing installation data.":
                case "Incomplete payload.":
                case "Unsafe path in package.":
                case "Invalid archive inventory.":
                case "Setup failed its integrity check. No copy was installed.":
                case "The embedded offline runtime failed its integrity check.":
                case "The versioned application files do not match.":
                    return en?"The package is incomplete or failed verification. Run a verified copy of Setup.":
                        "بسته ناقص است یا بررسی نهایی آن ناموفق بود. نسخهٔ معتبر نصب‌کننده را دوباره اجرا کنید.";
                case "Cannot check destination free space.":
                    return en?s:"بررسی فضای خالی مقصد ممکن نشد.";
                case "The existing folder is not a managed Fast Viewshed installation. No files replaced.":
                case "Unrecognized program directory.":
                case "No managed Fast Viewshed installation was found.":
                case "نسخهٔ نصب‌شدهٔ معتبر پیدا نشد.":
                    return en?"No valid managed Studio installation was found in this folder.":
                        "نصب معتبر برنامه در این پوشه پیدا نشد.";
                case "Invalid recovery journal. Keep the backup folder intact.":
                case "An earlier transaction is not resolved.":
                    return en?"An earlier installation has not finished recovery. Keep the backup folder intact.":
                        "بازیابی نصب قبلی کامل نشده است. پوشهٔ پشتیبان را دست‌نخورده نگه دارید.";
                case "نسخهٔ پشتیبان معتبر پیدا نشد.":
                case "نسخهٔ پشتیبان مناسبی برای بازگردانی پیدا نشد.":
                case "Unrecognized backup.":
                case "Backup verification failed.":
                case "Wrong runtime.":
                    return en?"No verified backup is available for restore.":"نسخهٔ پشتیبان معتبر برای بازگردانی پیدا نشد.";
                case "Installation inventory not found. The folder was kept intact.":
                case "Invalid installation inventory. No files removed.":
                case "Invalid inventory entry.":
                case "Incomplete installation inventory.":
                case "Launcher differs from the installed inventory.":
                case "The installed application version does not match its launcher.":
                    return en?"The application files or inventory do not match. Repair with the original installer.":
                        "فایل‌های برنامه با فهرست نصب سازگار نیستند. برنامه را با نصب‌کنندهٔ اصلی ترمیم کنید.";
                case "نصب یا نگهداری دیگری در جریان است. کمی بعد دوباره تلاش کنید.":
                    return en?"Another setup or maintenance operation is running. Try again shortly.":s;
                case "برنامه و پنجره‌های قبلی آن را ببندید و دوباره تلاش کنید.":
                    return en?"Close all open Studio windows, then try again.":s;
                case "بررسی نهایی فایل‌های برنامه کامل نشد. نسخهٔ معتبر نصب‌کننده را دوباره اجرا کنید.":
                    return en?"Final verification failed. Run a verified copy of Setup.":s;
                case "آماده‌سازی آفلاین کامل نشد. فضای آزاد و دسترسی پوشه را بررسی و از بستهٔ معتبر دوباره نصب کنید.":
                case "محیط اجرای آفلاین آماده نشد. بسته و فضای دیسک را بررسی کنید.":
                    return en?"Offline setup failed. Check free space and folder access, then use a verified package.":s;
                case "این نام در فهرست شروع به فایل دیگری تعلق دارد. فایل قبلی دست‌نخورده ماند.":
                case "یک ورودی دیگر با همین نام در منوی شروع وجود دارد. فایل قبلی حفظ شد.":
                case "ورودی منوی شروع به این نصب تعلق ندارد. فایل قبلی حفظ شد.":
                case "نام ورودی شروع از قبل رزرو شده است.":
                    return en?"Another Start menu entry uses this name. The existing entry was preserved.":s;
                case "Missing Windows shell folder.":
                case "پوشهٔ دسکتاپ یا منوی شروع در دسترس این حساب نیست.":
                    return en?"This account cannot access the Desktop or Start menu folder.":
                        "پوشهٔ دسکتاپ یا منوی شروع در دسترس این حساب نیست.";
                case "پوشهٔ مبدأ در دسترس نیست یا مقصد از قبل وجود دارد. فایلی جایگزین نشد.":
                    return en?"The source folder is unavailable or the destination already exists. No file was replaced.":s;
                case "Windows Start and Desktop locations must be separate.":
                    return en?s:"محل منوی شروع و دسکتاپ باید جدا باشد.";
                case "ورودی ویندوز شامل اطلاعات ناشناخته است.":
                case "ورودی ویندوز متعلق به نصب دیگری است.":
                case "مشخصات ثبت ویندوز با این نسخه سازگار نیست. فایل‌ها تغییر نکردند.":
                    return en?"The Windows registration does not match this installation. No files were changed.":s;
                case "نشانی ثبت‌شده با نصب فعلی مطابقت ندارد. فایل‌ها تغییر نکردند.":
                case "مسیر نصب تغییر کرده است. دوباره تلاش کنید.":
                    return en?"The registered path has changed. Check the installed location and try again.":s;
                case Platform.PathTooLong:
                    return en?"The final path including FVSStudio must be 54 characters or fewer. Choose a shorter folder.":s;
                case Platform.InvalidFolder:
                    return en?"Enter a full local path, such as D:\\Apps. Relative and network paths are not allowed.":s;
                case Platform.UnsafeFolder:
                    return en?"Choose a valid folder without reserved names or shell characters.":s;
                case Platform.UnavailableDrive:
                    return en?"Choose an available, fixed local drive.":s;
                case Platform.OccupiedFolder:
                    return en?"A file occupies part of this path. Choose a different folder.":s;
                case "این نسخه قبلاً در مسیر دیگری نصب شده است. ابتدا محل ثبت‌شده را بررسی کنید.":
                    return en?"Studio is already installed elsewhere. Check the registered location.":s;
                case "نام برنامه روی دسکتاپ به فایل دیگری تعلق دارد. ابتدا نام فایل دیگر را تغییر دهید.":
                case "نام برنامه روی دسکتاپ به فایل دیگری تعلق دارد. برای جلوگیری از ایجاد دو آیکون، ابتدا نام فایل دیگر را تغییر دهید.":
                    return en?"A different file uses the Studio name on the desktop. Rename that file first.":s;
                case "پوشهٔ جدید باید جدا از مسیر نصب قبلی باشد.":
                    return en?"Choose a folder separate from the previous installation.":s;
                case "در این محل فایل‌هایی متعلق به نصب دیگری وجود دارد.":
                    return en?"This location contains files from another installation.":s;
                case "پوشهٔ مقصد خالی نیست. پوشهٔ دیگری انتخاب کنید.":
                    return en?"The destination is not empty. Choose another folder.":s;
                case "مسیر شروع با نصب فعلی یکسان نیست. فایل‌های پیشین حفظ شدند.":
                case "ورودی منوی شروع تغییر کرده است.":
                case "مسیر کامل ثبت‌شده در منوی شروع با محل نصب تطبیق ندارد.":
                case "شناسهٔ برنامه در منوی شروع ثبت نشد.":
                    return en?"The Start menu entry could not be verified. Check the program location.":s;
                case "Unexpected desktop registration.":
                case "Desktop copy failed verification.":
                case "Desktop file was changed. It was preserved.":
                case "Desktop entry changed during installation.":
                case "Unable to verify the desktop executable.":
                case "فایل دسکتاپ هنگام حذف تغییر کرد.":
                    return en?"The desktop application changed or could not be verified. Check the desktop file.":
                        "فایل اجرایی دسکتاپ تغییر کرده یا تأیید نشد. فایل دسکتاپ را بررسی کنید.";
                case "نصب قبلی کامل نیست یا فایل‌های آن تغییر کرده‌اند. ابتدا همان نسخه را با نصب‌کنندهٔ معتبر ترمیم کنید.":
                    return en?"The previous installation is incomplete or changed. Repair it with its original installer first.":s;
                case "صادرکنندهٔ این نصب‌کننده با برنامهٔ موجود متفاوت است. از نصب‌کنندهٔ همان صادرکننده استفاده کنید.":
                    return en?"The license issuer differs. Use an installer from the same issuer as the installed copy.":s;
                case "فایل موجود تغییر کرده است. برای حفظ اطلاعات، عملیات متوقف شد.":
                    return en?"An existing file changed. Setup stopped to protect your data.":s;
                case "یک پروندهٔ دیگر در جای آیکون قبلی است. بازگردانی فایل‌های شما را جایگزین نمی‌کند.":
                    return en?"A different file occupies the old icon location. Restore will not replace your file.":s;
                case "Select the FastViewshed.exe from an existing licensed installation.":
                case "Unable to open the existing launcher as a data file.":
                case "Original logo or public verification key is missing.":
                case "Invalid resource size.":
                case "Cannot read launcher resource.":
                case "Public key file is too large.":
                case "Use only the original FastViewshed public_key.json. No key was created or replaced.":
                    return en?"The existing launcher or issuer could not be verified. Use the original installer.":
                        "راه‌انداز قبلی یا صادرکنندهٔ آن تأیید نشد. از نصب‌کنندهٔ اصلی استفاده کنید.";
            }
            if(s.StartsWith("فضای خالی دیسک کافی نیست.",StringComparison.Ordinal) || (error.HResult & 65535)==112)
                return en?"Insufficient disk space. Free at least 4 GB for setup.":
                    "فضای خالی دیسک کافی نیست. دست‌کم ۴ گیگابایت فضا برای نصب آزاد کنید.";
            if(s.StartsWith("A backup file is damaged.",StringComparison.Ordinal))
                return en?"A backup file is damaged. Nothing was restored.":"یک فایل پشتیبان آسیب دیده است. چیزی بازگردانی نشد.";
            if(s.StartsWith("Missing or invalid input:",StringComparison.Ordinal) ||
               s.StartsWith("Incomplete extraction of ",StringComparison.Ordinal) ||
               s.StartsWith("Incomplete file: ",StringComparison.Ordinal))
                return en?"A required file is missing or incomplete. Check the installation package.":
                    "فایل ضروری پیدا نشد یا ناقص است. بستهٔ نصب را بررسی کنید.";
            if(error is UnauthorizedAccessException || error is System.Security.SecurityException)
                return en?"Access denied. Choose a writable folder for this account.":
                    "دسترسی مجاز نیست. یک پوشه با دسترسی نوشتن برای این حساب انتخاب کنید.";
            if(error is PathTooLongException || error is DirectoryNotFoundException || error is ArgumentException)
                return en?"Choose a shorter existing folder with a valid Windows path.":
                    "یک پوشهٔ موجود با مسیر کوتاه و معتبر ویندوز انتخاب کنید.";
            if(error is IOException)
                return en?"Cannot read or write files. Check folder access and close programs using those files.":
                    "خواندن یا نوشتن فایل ممکن نشد. دسترسی پوشه را بررسی کنید و برنامه‌هایی را که فایل را باز کرده‌اند ببندید.";
            return en?"Windows could not complete the operation. Check permissions and retry with a verified installer.":
                "ویندوز نتوانست عملیات را کامل کند. دسترسی‌ها را بررسی کنید و با نصب‌کنندهٔ معتبر دوباره تلاش کنید.";
        }
    }
}
