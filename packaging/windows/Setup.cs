using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

namespace Studio370 {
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
                File.ReadAllText(Path.Combine(dir,"VERSION.txt")).Trim()=="3.7.0",
                "The versioned application files do not match.");
            Store.Mark(dir);
        }
        static void Verify() {
            string root=Path.Combine(Path.GetTempPath(),"FVS370-check-"+Guid.NewGuid().ToString("N"));
            Product.LocalOnly(root);
            Directory.CreateDirectory(root);
            try {
                Stage(root);
                Product.Check(Store.Owned(root),"Incomplete payload.");
                Console.WriteLine("PASS 3.7.0 x64 package: verified all resources and extracted the application. No Windows installation or activation performed.");
            } finally { Product.CleanTemporary(root); }
        }
        static string Install(bool desktop,Action<int,string> progress) {
            Product.RequireHost();
            var store=new Store(Product.Root);
            Product.Check(store.Home.Length <= 54 && store.Home.IndexOfAny(new char[]{'%','!','\r','\n'})<0,
                "This Windows profile path is too long or contains characters incompatible with the offline runtime. No files replaced.");
            string saved=null;
            using (store.Lock()) {
                Platform.CheckNotRunning();
                store.Recover();
                Product.FreeSpace(store.Home,4L * 1024 * 1024 * 1024);
                progress(8,"کنترل سلامت فایل‌ها و آماده‌سازی نسخهٔ جدید");
                string staging=store.NewStage();
                try {
                    Stage(staging);
                    progress(31,"پشتیبان‌گیری و بررسی محل نصب");
                    if (!Directory.Exists(store.App)) saved=Platform.SnapshotPrevious(store);
                    Platform.CheckNotRunning();
                    var old=store.Apply(staging, app => {
                        progress(43,"آماده‌سازی آفلاین Python، GDAL و Qt ممکن است چند دقیقه طول بکشد.");
                        Platform.Initialize(app);
                        progress(82,"ثبت فهرست فایل‌ها برای بازگردانی و حذف ایمن");
                        Inventory.Record(app);
                    }, app => {
                        progress(95,"ثبت برنامه در منوی شروع و تنظیمات ویندوز");
                        Platform.Register(app,desktop);
                    });
                    if (old!=null) saved=old;
                } finally { Product.CleanTemporary(staging); }
            }
            return "نصب نسخهٔ ۳٫۷٫۰ انجام شد. برنامه را از منوی Start باز کنید.\r\n"+store.App+
                   (saved==null ? "" : "\r\nپشتیبان:\r\n"+saved);
        }
        [STAThread] static int Main(string[] args) {
            bool cli=args.Length>0;
            try {
                if (args.Length==1 && args[0]=="--verify") { Verify(); return 0; }
                Product.RequireHost();
                if (cli) {
                    Product.Check(args.Length==1 && args[0]=="--quiet","Valid options: --verify or --quiet.");
                    Install(true, delegate {});
                } else {
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    var form=new Wizard(false,Path.Combine(Product.Root,"App"));
                    form.StartButton.Click+=delegate {
                        bool shortcut=form.Option.Checked;
                        form.Begin(()=>Install(shortcut,form.Report));
                    };
                    Application.Run(form);
                }
                return 0;
            } catch (Exception ex) {
                if (!cli) MessageBox.Show(ex.Message,Product.Name,MessageBoxButtons.OK,MessageBoxIcon.Error);
                else Console.Error.WriteLine(ex.Message);
                return 1;
            }
        }
    }
}
