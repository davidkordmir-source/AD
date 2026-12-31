// The single offline owner entry point. No signing, license issuance or installation.
using System;
using System.IO;
using System.IO.Compression;
using System.Collections.Generic;
using System.Diagnostics;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace Studio {
    internal static class Offline {
        internal static readonly string Root = Path.GetDirectoryName(typeof(Offline).Assembly.Location);
        internal static readonly string Out = Path.Combine(Root, "Output");
        static string Incomplete { get { return DisplayLanguage.Pick("بستهٔ آفلاین ناقص یا تغییر کرده است. فایل اصلی را دوباره در یک پوشهٔ محلی خالی باز کنید.","‎Offline kit incomplete or modified. Extract the original ZIP into an empty local folder."); } }
        internal static string SafeError(Exception problem) {
            if (problem is UnauthorizedAccessException) return DisplayLanguage.Pick("دسترسی خواندن کیت و نوشتن خروجی را بررسی کنید.","Check read access to the kit and write access to the output folder.");
            if (problem is PathTooLongException) return DisplayLanguage.Pick("طول مسیر فایل از حد ویندوز بیشتر است. نام یکی از پوشه‌ها را کوتاه کنید.","File path exceeds the Windows limit. Shorten a folder name.");
            if (problem is InvalidDataException && problem.Message.Length > 0 && problem.Message[0] > 127) return problem.Message;
            if (problem is IOException) return DisplayLanguage.Pick("دسترسی به فایل ممکن نیست. فضای آزاد، بسته بودن فایل و اجازهٔ نوشتن را بررسی کنید.","Check available space, file locks and write permissions.");
            return DisplayLanguage.Pick("ساخت کامل نشد. ورودی‌ها، بستهٔ اصلی و ‎.NET Framework 4.7.2 یا جدیدتر را بررسی کنید.","Build failed. Check the inputs, original kit and .NET Framework 4.7.2 or newer.");
        }
        internal static byte[] PublicInput(string file) {
            string name=Path.GetFileName(file);
            bool key=String.Equals(name,"public_key.json",StringComparison.OrdinalIgnoreCase);
            Product.Check(key || String.Equals(name,"FastViewshed.exe",StringComparison.OrdinalIgnoreCase),
                DisplayLanguage.Pick("فقط فایل عمومی یا راه‌انداز معتبر صادرکننده را انتخاب کنید.","‎Choose only a trusted public key or original application EXE."));
            try {
                byte[] data=key ? Product.ReadSmall(file,8192) : Branding.Resource(file,102);
                return Branding.PublicOnly(data);
            } catch(Exception) {
                throw new InvalidDataException(DisplayLanguage.Pick("فایل عمومی صادرکننده خوانده نشد یا با قالب مجوز برنامه سازگار نیست.","‎Unreadable or incompatible issuer public key."));
            }
        }
        internal static byte[] Startup(string file) {
            bool embedded=String.Equals(Path.GetFileName(file),"FastViewshed.exe",StringComparison.OrdinalIgnoreCase);
            Product.Check(embedded || String.Equals(Path.GetExtension(file),".png",StringComparison.OrdinalIgnoreCase),
                          DisplayLanguage.Pick("تصویر صفحهٔ شروع باید PNG باشد.","‎The startup image must be a PNG."));
            try {
                return Branding.Logo(embedded ? Branding.Resource(file,101) : Product.ReadSmall(file,32*1024*1024));
            } catch(Exception) {
                throw new InvalidDataException(DisplayLanguage.Pick("PNG خوانا و دارای بخش مرئی انتخاب کنید. حداکثر ۳۲ مگابایت و ۲۴ میلیون پیکسل.","‎Choose a visible PNG up to 32 MB and 24 megapixels."));
            }
        }
        internal static void VerifySource() {
            Product.RequireHost();
            Product.LocalOnly(Root);
            var folder=Path.Combine(Root,"Source");
            var index=Path.Combine(folder,"MANIFEST.json");
            try {
                var data=Product.ReadSmall(index,1024*1024);
                Product.Check(Product.Hash(data)==KitPins.Manifest,Incomplete);
                var serializer=new JavaScriptSerializer();
                var json=serializer.Deserialize<Dictionary<string,object>>(Product.Utf8.GetString(data));
                var files=(Dictionary<string,object>)json["files"];
                foreach (var row in files) {
                    var entry=(Dictionary<string,object>)row.Value;
                    var path=Path.Combine(folder,Product.Relative(row.Key));
                    Product.LocalOnly(path);
                    Product.Check(new FileInfo(path).Length==Convert.ToInt64(entry["size"]) &&
                                  Product.Hash(path)==(string)entry["sha256"], Incomplete);
                }
            } catch(PathTooLongException) { throw; }
            catch(UnauthorizedAccessException) { throw; }
            catch(Exception) { throw new InvalidDataException(Incomplete); }
        }

        // Use only the interpreter, DLLs and Python standard library from the pinned runtime.
        // Do not import the GIS application, read a profile or activate any license.
        static void Interpreter(string archive, string root) {
            using (var input = File.OpenRead(archive)) {
                Product.Check(Product.Hash(input) == Product.RuntimeHash, "Incorrect offline runtime SHA-256.");
                input.Position = 0;
                using (var zip = new ZipArchive(input, ZipArchiveMode.Read)) {
                    Product.Check(zip.Entries.Count == 22844, "Unexpected runtime contents.");
                    foreach (var entry in zip.Entries) {
                        string name = entry.FullName.ToLowerInvariant();
                        if (name.EndsWith("/") || name.Contains("/__pycache__/")) continue;
                        bool dll = name.EndsWith(".dll") && (name.IndexOf('/') < 0 || name.StartsWith("library/bin/"));
                        bool library = name.StartsWith("lib/") && !name.StartsWith("lib/site-packages/")
                                         && !name.StartsWith("lib/test/") && name.EndsWith(".py");
                        if (!dll && !library && !name.StartsWith("dlls/") && name != "python.exe") continue;
                        string target = Path.Combine(root, Product.Relative(entry.FullName));
                        Product.LocalOnly(target);
                        Directory.CreateDirectory(Path.GetDirectoryName(target));
                        using (var src = entry.Open())
                        using (var dst = File.Open(target, FileMode.CreateNew, FileAccess.Write)) {
                            src.CopyTo(dst);
                            Product.Check(dst.Length == entry.Length, "Incomplete Python runtime.");
                        }
                    }
                }
            }
        }
        static string Q(string input) { return Product.Quote(input); }

        internal static string Build(byte[] publicData, byte[] png, Action<int,string> progress) {
            bool created;
            using(var gate=new System.Threading.Mutex(false,"FastViewshed.StudioUltra.OwnerBuild",out created)) {
                Product.Check(created,DisplayLanguage.Pick("یک خروجی دیگر در حال ساخت است. پس از پایان آن دوباره تلاش کنید.","‎A build is already in progress. Try again when it finishes."));
                return BuildAlone(publicData,png,progress);
            }
        }
        static string BuildAlone(byte[] publicData,byte[] png,Action<int,string> progress) {
            bool prepare = (publicData==null && png==null);
            Product.Check(prepare || (publicData!=null && png!=null),DisplayLanguage.Pick("ابتدا تأییدکنندهٔ عمومی و تصویر شروع را انتخاب کنید.","‎Select a public verifier and a startup image first."));
            progress(3,DisplayLanguage.Pick("بررسی فایل‌های کیت","Checking kit files"));
            VerifySource();
            var deps=Path.Combine(Root,"Dependencies");
            var runtime=Path.Combine(deps,"runtime_win64.zip");
            var script=Path.Combine(Root,"Source","tools","build.py");
            var token=Product.Token();
            // Loading the kit never depends on its length, current directory or drive.
            // Only compiler scratch files need extra room for runtime and SDK subfolders.
            // Staging beside Output keeps the final two-file commit on one volume.
            var delivery=Path.Combine(Root,".session-"+token);
            var work=delivery;
            if(delivery.Length>125 || delivery.IndexOf(';')>=0 || delivery.IndexOf(',')>=0) {
                string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                work=Path.Combine(local, "FVS-work-"+Guid.NewGuid().ToString("N"));
                Product.Check(!String.IsNullOrEmpty(local) && work.IndexOf(';')<0,DisplayLanguage.Pick(
                    "مسیر موقت حساب ویندوز برای ساخت مناسب نیست.","‎The Windows profile cannot provide a safe build directory."));
            }
            bool separate=work!=delivery;
            var target=Path.Combine(work,"Build");
            var python=Path.Combine(work,"py");
            var final=Path.Combine(Out,"Build-"+token);
            Product.LocalOnly(Out);
            Product.LocalOnly(runtime);
            Product.LocalOnly(work);
            Product.LocalOnly(delivery);
            Product.LocalOnly(final);
            if(Path.Combine(final,Product.SetupName+".sha256").Length>=260 ||
                Path.Combine(delivery,"Reservation",Product.SetupName+".sha256").Length>=260)
                throw new PathTooLongException();
            Product.Check(File.Exists(runtime), Incomplete);
            Product.Check(new DriveInfo(Path.GetPathRoot(work)).AvailableFreeSpace>=6L*1024*1024*1024,
                          DisplayLanguage.Pick("برای ساخت حداقل ۶ گیگابایت فضای خالی لازم است.","‎At least 6 GB of free space is required."));
            if(separate) {
                Product.Check(new DriveInfo(Path.GetPathRoot(delivery)).AvailableFreeSpace>=1073741824L,
                    DisplayLanguage.Pick("برای خروجی یک گیگابایت فضای خالی لازم است.","‎The output drive needs 1 GB of free space."));
                Product.Check(!Directory.Exists(delivery) && !File.Exists(delivery),"Output staging path occupied.");
            }
            Product.Check(!Directory.Exists(work) && !File.Exists(work),DisplayLanguage.Pick("این مسیر موقت قبلاً استفاده شده است. دوباره تلاش کنید.","‎Temporary path already used. Try again."));
            bool cleaned=false;
            Directory.CreateDirectory(work);
            try {
                Product.LocalOnly(work);
                Directory.CreateDirectory(python);
                progress(9,DisplayLanguage.Pick("کنترل محیط اجرای آفلاین","Checking offline runtime"));
                Interpreter(runtime,python);
                var command="-I -B -S -X utf8 -u "+Q(script)+(prepare?" prepare":" setup")+
                        " --dependencies "+Q(deps)+" --out "+Q(target);
                if(!prepare) {
                    var key=Path.Combine(work,"public_key.json");
                    var logo=Path.Combine(work,"startup.png");
                    // Only normalized public fields and the exact accepted preview image.
                    Product.WriteNew(key, Branding.PublicOnly(publicData));
                    Product.WriteNew(logo, png);
                    command+=" --public-key "+Q(key)+" --logo "+Q(logo);
                }
                progress(23,DisplayLanguage.Pick("بررسی وابستگی‌ها و فایل‌های برنامه","Checking dependencies and application files"));
                var start=new ProcessStartInfo(Path.Combine(python,"python.exe"),command) {
                    UseShellExecute=false, WorkingDirectory=python, CreateNoWindow=true,
                    RedirectStandardOutput=true, RedirectStandardError=true,
                    StandardOutputEncoding=Product.Utf8,StandardErrorEncoding=Product.Utf8
                };
                start.EnvironmentVariables["PATH"]=python+";"+ Path.Combine(python,@"Library\bin")+
                    ";"+Path.Combine(python,"DLLs")+";"+Environment.SystemDirectory+";"+
                    Environment.GetFolderPath(Environment.SpecialFolder.Windows);
                start.EnvironmentVariables["TEMP"]=work;
                start.EnvironmentVariables["TMP"]=work;
                start.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
                start.EnvironmentVariables["PROJ_NETWORK"]="OFF";
                using(var child=new Process()) {
                    child.StartInfo=start;
                    child.ErrorDataReceived+=delegate { }; // Do not copy arbitrary paths into logs.
                    child.Start(); child.BeginErrorReadLine();
                    // Accept only fixed stage labels and numeric compiler diagnostics.
                    // Do not copy arbitrary filenames or untrusted input into UI errors or logs.
                    string line,step=DisplayLanguage.Pick("بررسی ورودی‌ها","Checking inputs"),code="";
                    int checkedCopies=0;
                    while((line=child.StandardOutput.ReadLine())!=null) {
                        if(line.StartsWith("PASS all "))progress(43,step=DisplayLanguage.Pick("تهیهٔ بستهٔ مستقل","Preparing standalone package"));
                        else if(line.StartsWith("PASS 147 "))progress(57,step=DisplayLanguage.Pick("ساخت ابزار نگهداری","Building maintenance tool"));
                        else if(line.StartsWith("PASS Windows "))progress(63,step=DisplayLanguage.Pick("کنترل منابع عمومی","Checking public resources"));
                        else if(line=="FVS resource")progress(64,step=DisplayLanguage.Pick("آماده‌سازی نشان و تصویر شروع","Preparing icon and startup image"));
                        else if(line=="FVS launcher")progress(66,step=DisplayLanguage.Pick("ساخت راه‌انداز برنامه","Building app launcher"));
                        else if(line=="FVS installer")progress(69,step=DisplayLanguage.Pick("ساخت نصب‌کنندهٔ ۶۴ بیتی","Creating 64-bit installer"));
                        else if(line=="FVS verification")progress(74,step=DisplayLanguage.Pick("آزمون سلامت نصب‌کننده","Testing installer integrity"));
                        else if(line=="FVS output")progress(84,step=DisplayLanguage.Pick("بررسی نسخهٔ خروجی مشتری","Checking customer build"));
                        else if(line.StartsWith("PASS 3."))progress(++checkedCopies==1?79:91,step=DisplayLanguage.Pick("کنترل صحت نسخهٔ مشتری","Verifying customer package"));
                        else if(line=="FVS io-112")code=DisplayLanguage.Pick("فضای آزاد کافی نیست.","Not enough free space.");
                        else if(line=="FVS io-32"||line=="FVS io-33")code=DisplayLanguage.Pick("یک فایل هنوز باز است.","A file is still open.");
                        else if(line=="FVS io-5")code=DisplayLanguage.Pick("دسترسی به فایل مجاز نیست.","Access denied.");
                        else if(line=="FVS io-206")code=DisplayLanguage.Pick("مسیر را کوتاه‌تر کنید.","Use a shorter path.");
                        else {
                            var error=System.Text.RegularExpressions.Regex.Match(line,@"\berror (CS[0-9]{4})\b");
                            if(error.Success)code=error.Groups[1].Value;
                        }
                    }
                    child.WaitForExit();
                    Product.Check(child.ExitCode==0,DisplayLanguage.Pick("خطا در مرحلهٔ «","‎Failed during “")+step+DisplayLanguage.Pick("». ","”. ")+(code==""?
                        DisplayLanguage.Pick("فضای خالی، کیت و ‎.NET ویندوز را بررسی کنید.","Check free space, the kit and .NET for Windows."):code));
                }
                if(prepare) { progress(100,DisplayLanguage.Pick("کنترل کیت تکمیل شد","Kit verified")); return null; }
                progress(94,DisplayLanguage.Pick("تطبیق هش نصب‌کننده","Matching installer checksum"));
                var customer=Path.Combine(target,"Customer");
                var setup=Path.Combine(customer,Product.SetupName);
                Product.LocalOnly(setup);
                Product.LocalOnly(setup+".sha256");
                string tested=Product.Hash(setup);
                Product.Check(Directory.GetFileSystemEntries(customer).Length==2 &&
                    File.ReadAllText(setup+".sha256").Trim()==tested+"  "+Product.SetupName,
                    DisplayLanguage.Pick("هش نصب‌کننده یکسان نیست. فایل قبلی حفظ شد.","‎Installer checksums differ. Previous file preserved."));
                progress(97,DisplayLanguage.Pick("انتقال امن به پوشهٔ خروجی","Moving files safely to output"));
                Directory.CreateDirectory(Out);
                Product.LocalOnly(final);
                progress(98,DisplayLanguage.Pick("کنترل نسخهٔ نهایی مشتری","Verifying final customer files"));
                if(separate) {
                    Product.LocalOnly(delivery);
                    Product.Check(!Directory.Exists(delivery) && !File.Exists(delivery),"Output staging path occupied.");
                    Directory.CreateDirectory(delivery);
                }
                try { Product.DeliverSetup(setup,tested,delivery,final); }
                finally { if(separate)Product.CleanTemporary(delivery); }
                progress(99,DisplayLanguage.Pick("پایان ساخت و بستن فایل‌ها","Finishing build and closing files"));
                Product.CleanTemporary(work);
                cleaned=true;
                progress(100,DisplayLanguage.Pick("فایل مشتری آماده است","Customer installer ready"));
                return final;
            } finally {
                // Only this invocation's new workspace, never Output or the selected files.
                if(!cleaned)Product.CleanTemporary(work);
            }
        }
        [STAThread] public static int Main(string[] args) {
            bool direct=args.Length==1 && args[0]=="--issuer";
            bool ui=direct || args.Length==0;
            try {
                if (ui) {
                    OwnerWindow.EnableDpi();
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    VerifySource();
                    using(var window=new OwnerWindow()) {
                        if(direct)window.Shown+=delegate{window.BeginInvoke(new Action(window.OpenIssuer));};
                        Application.Run(window);
                    }
                    return 0;
                }
                Action<int,string> ignored=delegate(int stage,string message) {
                    Console.Error.WriteLine("FVS-STAGE "+stage);
                };
                if(args.Length==1 && args[0]=="--prepare")Build(null,null,ignored);
                else if(args.Length==3 && args[0]=="--setup" &&
                    String.Equals(Path.GetExtension(args[2]),".png",StringComparison.OrdinalIgnoreCase))
                    Build(PublicInput(args[1]), Startup(args[2]),ignored);
                else return 2;
                return 0;
            } catch(Exception ex) {
                if(!ui)Console.Error.WriteLine("FVS-ERROR "+ex.GetType().Name+" "+ex.HResult.ToString("X8"));
                if(ui)MessageBox.Show(SafeError(ex),Product.Name,MessageBoxButtons.OK,MessageBoxIcon.Error,
                    MessageBoxDefaultButton.Button1,DisplayLanguage.English?(MessageBoxOptions)0:MessageBoxOptions.RightAlign|MessageBoxOptions.RtlReading);
                return 1;
            }
        }
    }
}
