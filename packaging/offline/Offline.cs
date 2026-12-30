// Compile locally with the Windows x64 .NET Framework compiler. No installation,
// external Python distribution, PowerShell policy change or network is needed.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;

namespace Studio371 {
    internal static class Offline {
        static string Select(string caption, string filter) {
            using (var pick = new OpenFileDialog()) {
                pick.Title = caption;
                pick.Filter = filter;
                pick.RestoreDirectory = true;
                pick.CheckFileExists = true;
                if (pick.ShowDialog() != DialogResult.OK) return null;
                return pick.FileName;
            }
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
        static string External(string path, string folder) {
            string full = Path.GetFullPath(path);
            Product.LocalOnly(full);
            Product.Check(File.Exists(full) && !full.StartsWith(folder+"\\", StringComparison.OrdinalIgnoreCase),
                "Use approved public inputs outside the offline kit.");
            return full;
        }
        [STAThread] public static int Main(string[] args) {
            bool interactive = args.Length == 0;
            try {
                Product.RequireHost();
                string folder = Directory.GetParent(AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\')).FullName;
                string tools = Path.Combine(folder, "Source", "tools", "build.py");
                string dependencies = Path.Combine(folder, "Dependencies");
                string runtime = Path.Combine(dependencies, "runtime_win64.zip");
                Product.LocalOnly(folder);
                Product.LocalOnly(tools);
                Product.LocalOnly(runtime);
                Product.Check(folder.Length <= 65 && File.Exists(tools) && File.Exists(runtime),
                    @"Extract the complete offline kit to a short local folder, e.g. C:\FVS371Kit.");
                bool prepare = args.Length == 1 && args[0] == "--prepare";
                string inputs = "";
                if (!prepare) {
                    Product.Check(interactive || (args.Length == 3 && args[0] == "--setup"),
                        "Use --prepare or --setup <public_key.json or FastViewshed.exe> <logo.png>.");
                    if (interactive) Application.EnableVisualStyles();
                    string id = interactive ? Select("کلید عمومی یا راه‌انداز معتبر صادرکنندهٔ اصلی",
                        "Original public identity|public_key.json;FastViewshed.exe") : args[1];
                    if (id == null) return 2;
                    string logo = interactive ? Select("لوگوی صفحهٔ آغاز  |  آیکون نقشه ثابت است",
                        "Startup image|*.png") : args[2];
                    if (logo == null) return 2;
                    id = External(id, folder);
                    logo = External(logo, folder);
                    string basename = Path.GetFileName(id).ToLowerInvariant();
                    Product.Check((basename == "public_key.json" || basename == "fastviewshed.exe")
                        && Path.GetExtension(logo).ToLowerInvariant() == ".png", "Use a public identity and startup PNG.");
                    inputs = (basename == "public_key.json" ? " --public-key " : " --launcher ") + Q(id) + " --logo " + Q(logo);
                }
                var target = Path.Combine(folder, "Builds", "Build-" + Product.Token());
                Product.LocalOnly(target);
                Product.FreeSpace(folder, 6L * 1024 * 1024 * 1024);
                var python = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "py");
                Product.Check(!Directory.Exists(python) && !File.Exists(python), "Use a fresh build directory.");
                Directory.CreateDirectory(python);
                try {
                    Console.WriteLine("Verifying the bundled x64 runtime and preparing a private local workspace...");
                    Interpreter(runtime, python);
                    string cmd = "-I -B -S -X utf8 -u " + Q(tools) + (prepare ? " prepare" : " setup")
                        + " --dependencies " + Q(dependencies) + " --out " + Q(target) + inputs;
                    var start = new ProcessStartInfo(Path.Combine(python,"python.exe"),cmd) {
                        UseShellExecute=false, WorkingDirectory=python
                    };
                    start.EnvironmentVariables["PATH"] = python + ";" + Path.Combine(python,@"Library\bin")
                        + ";" + Path.Combine(python,"DLLs") + ";" + Environment.SystemDirectory
                        + ";" + Environment.GetFolderPath(Environment.SpecialFolder.Windows);
                    start.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
                    start.EnvironmentVariables["PROJ_NETWORK"] = "OFF";
                    using (var child=Process.Start(start)) {
                        child.WaitForExit();
                        Product.Check(child.ExitCode==0, "Build stopped. Check the error above. No installation was started.");
                    }
                } finally {
                    // Only the new, uniquely scoped runtime made for this invocation.
                    Product.LocalOnly(python);
                    Product.CleanTemporary(python);
                }
                if (!prepare) {
                    string customer=Path.Combine(target,"Customer");
                    string setup=Path.Combine(customer,Product.SetupName);
                    Product.Check(File.Exists(setup) && File.Exists(setup+".sha256")
                        && Directory.GetFileSystemEntries(customer).Length==2, "Check the customer output.");
                    Console.WriteLine("Verified customer output: " + customer);
                    if (interactive) MessageBox.Show("فایل نصب مستقل و هش آن آماده‌اند.\r\n" + customer
                        + "\r\nفقط این دو فایل را به مشتری بدهید.", Product.Name,MessageBoxButtons.OK,MessageBoxIcon.Information);
                } else Console.WriteLine("Verified offline build without identity inputs: " + target);
                return 0;
            } catch (Exception ex) {
                Console.Error.WriteLine(ex.Message);
                if (interactive) MessageBox.Show(ex.Message,Product.Name,MessageBoxButtons.OK,MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
