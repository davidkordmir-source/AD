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
        const string Incomplete = "بستهٔ آفلاین ناقص یا تغییر کرده است. فایل اصلی را دوباره در یک پوشهٔ محلی خالی باز کنید.";
        internal static string SafeError(Exception problem) {
            if (problem is UnauthorizedAccessException) return "پوشه اجازهٔ نوشتن ندارد. کیت را به یک مسیر محلی قابل نوشتن منتقل کنید.";
            if (problem is PathTooLongException) return "مسیر طولانی است. کیت را در پوشهٔ کوتاه‌تری باز کنید.";
            if (problem is InvalidDataException && problem.Message.Length > 0 && problem.Message[0] > 127) return problem.Message;
            if (problem is IOException) return "دسترسی به فایل ممکن نیست. فضای آزاد، بسته بودن فایل و اجازهٔ نوشتن را بررسی کنید.";
            return "ساخت کامل نشد. ورودی‌ها، بستهٔ اصلی و ‎.NET Framework 4.7.2 یا جدیدتر را بررسی کنید.";
        }
        internal static byte[] PublicInput(string file) {
            string name=Path.GetFileName(file);
            bool key=String.Equals(name,"public_key.json",StringComparison.OrdinalIgnoreCase);
            Product.Check(key || String.Equals(name,"FastViewshed.exe",StringComparison.OrdinalIgnoreCase),
                "فقط فایل عمومی یا راه‌انداز معتبر صادرکننده را انتخاب کنید.");
            try {
                byte[] data=key ? Product.ReadSmall(file,8192) : Branding.Resource(file,102);
                return Branding.PublicOnly(data);
            } catch(Exception) {
                throw new InvalidDataException("فایل عمومی صادرکننده خوانده نشد یا با قالب مجوز برنامه سازگار نیست.");
            }
        }
        internal static byte[] Startup(string file) {
            bool embedded=String.Equals(Path.GetFileName(file),"FastViewshed.exe",StringComparison.OrdinalIgnoreCase);
            Product.Check(embedded || String.Equals(Path.GetExtension(file),".png",StringComparison.OrdinalIgnoreCase),
                          "تصویر صفحهٔ شروع باید PNG باشد.");
            try {
                return Branding.Logo(embedded ? Branding.Resource(file,101) : Product.ReadSmall(file,32*1024*1024));
            } catch(Exception) {
                throw new InvalidDataException("PNG خوانا و دارای بخش مرئی انتخاب کنید. حداکثر ۳۲ مگابایت و ۲۴ میلیون پیکسل.");
            }
        }
        internal static void VerifySource() {
            Product.RequireHost();
            Product.LocalOnly(Root);
            Product.Check(Root.Length<=70,@"کیت را در مسیر کوتاهی مانند C:\FVS-Studio باز کنید.");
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
            } catch (Exception) { throw new InvalidDataException(Incomplete); }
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
                Product.Check(created,"یک خروجی دیگر در حال ساخت است. پس از پایان آن دوباره تلاش کنید.");
                return BuildAlone(publicData,png,progress);
            }
        }
        static string BuildAlone(byte[] publicData,byte[] png,Action<int,string> progress) {
            bool prepare = (publicData==null && png==null);
            Product.Check(prepare || (publicData!=null && png!=null),"ابتدا تأییدکنندهٔ عمومی و تصویر شروع را انتخاب کنید.");
            progress(3,"بررسی فایل‌های کیت");
            VerifySource();
            var deps=Path.Combine(Root,"Dependencies");
            var runtime=Path.Combine(deps,"runtime_win64.zip");
            var script=Path.Combine(Root,"Source","tools","build.py");
            var token=Product.Token();
            var work=Path.Combine(Root,".session-"+token);
            var target=Path.Combine(work,"Build");
            var python=Path.Combine(work,"py");
            var final=Path.Combine(Out,"Build-"+token);
            Product.LocalOnly(Out);
            Product.LocalOnly(runtime);
            Product.LocalOnly(work);
            Product.Check(File.Exists(runtime), Incomplete);
            Product.Check(new DriveInfo(Path.GetPathRoot(Root)).AvailableFreeSpace>=6L*1024*1024*1024,
                          "برای ساخت حداقل ۶ گیگابایت فضای خالی لازم است.");
            Product.Check(!Directory.Exists(work) && !File.Exists(work),"این مسیر موقت قبلاً استفاده شده است. دوباره تلاش کنید.");
            Directory.CreateDirectory(python);
            bool cleaned=false;
            try {
                progress(9,"کنترل محیط اجرای آفلاین");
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
                progress(23,"بررسی وابستگی‌ها و فایل‌های برنامه");
                var start=new ProcessStartInfo(Path.Combine(python,"python.exe"),command) {
                    UseShellExecute=false, WorkingDirectory=python, CreateNoWindow=true,
                    RedirectStandardOutput=true, RedirectStandardError=true,
                    StandardOutputEncoding=Product.Utf8,StandardErrorEncoding=Product.Utf8
                };
                start.EnvironmentVariables["PATH"]=python+";"+ Path.Combine(python,@"Library\bin")+
                    ";"+Path.Combine(python,"DLLs")+";"+Environment.SystemDirectory+";"+
                    Environment.GetFolderPath(Environment.SpecialFolder.Windows);
                start.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
                start.EnvironmentVariables["PROJ_NETWORK"]="OFF";
                using(var child=new Process()) {
                    child.StartInfo=start;
                    child.ErrorDataReceived+=delegate { }; // Do not copy arbitrary paths into logs.
                    child.Start(); child.BeginErrorReadLine();
                    // Accept only fixed stage labels and numeric compiler diagnostics.
                    // Do not copy arbitrary filenames or untrusted input into UI errors or logs.
                    string line,step="بررسی ورودی‌ها",code="";
                    int checkedCopies=0;
                    while((line=child.StandardOutput.ReadLine())!=null) {
                        if(line.StartsWith("PASS all "))progress(43,step="تهیهٔ بستهٔ مستقل");
                        else if(line.StartsWith("PASS 142 "))progress(57,step="ساخت ابزار نگهداری");
                        else if(line.StartsWith("PASS Windows "))progress(63,step="کنترل منابع عمومی");
                        else if(line=="FVS resource")progress(64,step="آماده‌سازی نشان و تصویر شروع");
                        else if(line=="FVS launcher")progress(66,step="ساخت راه‌انداز برنامه");
                        else if(line=="FVS installer")progress(69,step="ساخت نصب‌کنندهٔ ۶۴ بیتی");
                        else if(line=="FVS verification")progress(74,step="آزمون سلامت نصب‌کننده");
                        else if(line=="FVS output")progress(84,step="بررسی نسخهٔ خروجی مشتری");
                        else if(line.StartsWith("PASS 3."))progress(++checkedCopies==1?79:91,step="کنترل صحت نسخهٔ مشتری");
                        else if(line=="FVS io-112")code="فضای آزاد کافی نیست.";
                        else if(line=="FVS io-32"||line=="FVS io-33")code="یک فایل هنوز باز است.";
                        else if(line=="FVS io-5")code="دسترسی به فایل مجاز نیست.";
                        else if(line=="FVS io-206")code="مسیر را کوتاه‌تر کنید.";
                        else {
                            var error=System.Text.RegularExpressions.Regex.Match(line,@"\berror (CS[0-9]{4})\b");
                            if(error.Success)code=error.Groups[1].Value;
                        }
                    }
                    child.WaitForExit();
                    Product.Check(child.ExitCode==0,"خطا در مرحلهٔ «"+step+"». "+(code==""?
                        "فضای خالی، کیت و ‎.NET ویندوز را بررسی کنید.":code));
                }
                if(prepare) { progress(100,"کنترل کیت تکمیل شد"); return null; }
                progress(94,"تطبیق هش نصب‌کننده");
                var customer=Path.Combine(target,"Customer");
                var setup=Path.Combine(customer,Product.SetupName);
                Product.LocalOnly(setup);
                Product.LocalOnly(setup+".sha256");
                string tested=Product.Hash(setup);
                Product.Check(Directory.GetFileSystemEntries(customer).Length==2 &&
                    File.ReadAllText(setup+".sha256").Trim()==tested+"  "+Product.SetupName,
                    "هش نصب‌کننده یکسان نیست. فایل قبلی حفظ شد.");
                progress(97,"انتقال امن به پوشهٔ خروجی");
                Directory.CreateDirectory(Out);
                Product.LocalOnly(final);
                progress(98,"کنترل نسخهٔ نهایی مشتری");
                Product.DeliverSetup(setup,tested,work,final);
                progress(99,"پایان ساخت و بستن فایل‌ها");
                Product.CleanTemporary(work);
                cleaned=true;
                progress(100,"فایل مشتری آماده است");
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
                    MessageBoxDefaultButton.Button1,MessageBoxOptions.RightAlign|MessageBoxOptions.RtlReading);
                return 1;
            }
        }
    }
}
