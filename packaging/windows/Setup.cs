using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

namespace Studio {
    internal static class Setup {
        static Stream Resource(string name,string expected) {
            var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
            Product.Check(stream != null && stream.CanSeek,"Missing installation data.");
            if (Product.Hash(stream) != expected) {
                stream.Dispose();
                throw new InvalidDataException("Setup failed its integrity check. No copy was installed.");
            }
            stream.Position=0;
            return stream;
        }
        static void Save(string asset,string hash,string path) {
            using (var source=Resource(asset,hash))
            using (var target=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                source.CopyTo(target);
            Product.Check(Product.Hash(path)==hash, "Incomplete file: "+asset);
        }
        internal static void Stage(string dir) {
            using (var body=Resource("Payload",Pins.Payload)) Product.Unpack(body,dir);
            Save("Launcher",Pins.Launcher,Path.Combine(dir,"FastViewshed.exe"));
            Save("Maintenance",Pins.Maintenance,Path.Combine(dir,"Maintenance.exe"));
            Save("Manager",Pins.Manager,Path.Combine(dir,"Manage.ps1"));
            Product.Check(Product.Hash(Path.Combine(dir,"runtime_win64.zip"))==Product.RuntimeHash,
                          "The embedded offline runtime failed its integrity check.");
            Product.Check(Product.Hash(Path.Combine(dir,"licensing.py"))==Pins.License &&
                Product.Hash(Path.Combine(dir,"desktop_customization.py"))==Pins.Brand &&
                Product.Hash(Path.Combine(dir,"FastViewshed_GUI.py"))==Pins.Gui &&
                Product.Hash(Path.Combine(dir,"professional_ui.py"))==Pins.Ui &&
                File.ReadAllText(Path.Combine(dir,"VERSION.txt")).Trim()==Product.Version,
                "The versioned application files do not match.");
            Store.Mark(dir);
        }
        static void Verify() {
            string root=Path.Combine(Path.GetTempPath(),"FVSStudio-check-"+Guid.NewGuid().ToString("N"));
            Product.LocalOnly(root);
            Directory.CreateDirectory(root);
            try {
                Stage(root);
                Product.Check(Store.Owned(root),"Incomplete payload.");
                Console.WriteLine("PASS "+Product.Version+" x64  "+DisplayLanguage.Pick(
                    "همهٔ منابع تأیید و فایل‌های برنامه استخراج شدند. برنامه نصب یا فعال نشد.",
                    "Verified all resources and extracted the application. No installation or activation was performed."));
            } finally { Product.CleanTemporary(root); }
        }
        static string Install(string selectedRoot,Action<int,string> progress) {
            Product.RequireHost();
            using (Platform.InstallGate()) {
            Platform.Preflight(selectedRoot,Platform.ExistingRoot());
            var store=new Store(selectedRoot);
            // Do not create a new folder tree when this volume cannot fit the package.
            if(!Directory.Exists(store.Home))Product.FreeSpace(store.Home,4L * 1024 * 1024 * 1024);
            string saved=null;
            using (store.Lock()) {
                Platform.CheckNotRunning();
                store.Recover();
                Product.FreeSpace(store.Home,4L * 1024 * 1024 * 1024);
                progress(8,DisplayLanguage.Pick("کنترل سلامت فایل‌ها و آماده‌سازی نسخهٔ جدید",
                        "Checking package integrity and preparing files"));
                string staging=store.NewStage();
                try {
                    Stage(staging);
                    progress(31,DisplayLanguage.Pick("پشتیبان‌گیری و بررسی محل نصب",
                        "Backing up files and checking the destination"));
                    Platform.FinishPending(store,staging);
                    var previous=Platform.InspectPrevious(store,staging);
                    if(previous.Count>0)saved=store.Backups;
                    else if (!Directory.Exists(store.App)) saved=Platform.SnapshotPrevious(store);
                    Platform.CheckNotRunning();
                    var old=store.Apply(staging, app => {
                        progress(43,DisplayLanguage.Pick("آماده‌سازی محیط آفلاین ممکن است چند دقیقه طول بکشد.",
                            "Preparing the offline environment. This may take a few minutes."));
                        Platform.Initialize(app);
                        progress(82,DisplayLanguage.Pick("ثبت فهرست فایل‌ها برای بازگردانی و حذف ایمن",
                            "Recording files for safe restore and removal"));
                        Inventory.Record(app);
                    }, app => {
                        progress(95,DisplayLanguage.Pick("ثبت در فهرست برنامه‌ها و ساخت فایل اجرایی دسکتاپ",
                            "Registering Studio in Windows and creating the desktop application"));
                        Platform.RegisterUpgrade(app,previous);
                    });
                    if (old!=null) saved=old;
                } finally { Product.CleanTemporary(staging); }
            }
            return saved;
            }
        }
        static string Restore(string selectedRoot,Action<int,string> progress) {
            using(Platform.InstallGate()) {
                Platform.CheckNotRunning();
                Product.Check(Platform.ExistingRoot()==selectedRoot,"مسیر نصب تغییر کرده است. دوباره تلاش کنید.");
                var store=new Store(selectedRoot);
                using(store.Lock()) {
                    store.Recover();progress(18,DisplayLanguage.Pick("کنترل نسخهٔ پشتیبان و ثبت ویندوز",
                        "Checking the backup and Windows registration"));
                    return Platform.Rollback(store);
                }
            }
        }
        [STAThread] static int Main(string[] args) {
            bool cli=args.Length>0;
            try {
                if (args.Length==1 && args[0]=="--verify") { Verify(); return 0; }
                Product.RequireHost();
                if (cli) {
                    Product.Check(args.Length==1 && args[0]=="--quiet","Valid options: --verify or --quiet.");
                    Install(Platform.ExistingRoot()??Product.Root,delegate {});
                } else {
                    Wizard.EnableDpi();
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    bool upgrade;
                    var registered=Platform.ExistingRoot(out upgrade);
                    using(var form=new Wizard(registered??Product.Root,registered!=null)) {
                        form.InstallAction=delegate(string location,Action<int,string> progress) {
                            return Install(location,progress);
                        };
                        form.ConfigureExisting(upgrade || Platform.LegacyPresent(),Platform.CanRestore(registered)?
                            new Func<string,Action<int,string>,string>(Restore):null);
                        Application.Run(form);
                        return form.Result;
                    }
                }
                return 0;
            } catch (Exception ex) {
                if (!cli) InstallDialog.Notify(null,InstallDialog.Problem(ex,DisplayLanguage.English),true);
                else Console.Error.WriteLine("FAIL "+ex.GetType().Name+"  "+InstallDialog.Problem(ex,DisplayLanguage.English));
                return 1;
            }
        }
    }
}
