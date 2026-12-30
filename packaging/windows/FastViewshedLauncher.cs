using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;


[assembly: System.Reflection.AssemblyProduct("Fast Viewshed Studio Ultra")]
[assembly: System.Reflection.AssemblyVersion("3.7.1.0")]
[assembly: System.Reflection.AssemblyFileVersion("3.7.1.0")]
internal static class FastViewshedLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        using (var running = new System.Threading.Mutex(false, "FastViewshed.Studio371.Running"))
        {
            return Start(args);
        }
    }

    private static string Digest(string file)
    {
        using (var input=File.OpenRead(file))
        using (var sha=SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
    }
    private static void Local(string file)
    {
        string full = Path.GetFullPath(file);
        if (full.StartsWith(@"\\", StringComparison.Ordinal)) throw new IOException("A local application folder is required.");
        for (var item = new DirectoryInfo(full); item != null; item = item.Parent)
            if ((File.GetAttributes(item.FullName) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("An installation path points to a link.");
    }
    // One native Windows GUI entry point, in both Start and the Desktop EXE.
    // Never resolve launch commands against the desktop or the working directory.
    internal static string ResolveInstallation(string local, string runningImage)
    {
        if (String.IsNullOrWhiteSpace(local) || !Path.IsPathRooted(local))
            throw new IOException("Windows did not supply a local application path.");
        string standard=Path.Combine(local, "Programs", "FVS371");
        string app=Path.Combine(standard.Length<=54?standard:Path.Combine(local,"FVS371"), "App");
        return ResolveAt(app,runningImage);
    }
    // A custom location is a candidate, never a command. Require the exact
    // managed child, a local drive and the same bytes as this running EXE.
    internal static string ResolveAt(string app,string runningImage)
    {
        if(String.IsNullOrWhiteSpace(app) || !Path.IsPathRooted(app) || app.StartsWith(@"\\",StringComparison.Ordinal)
            || !String.Equals(app,Path.GetFullPath(app),StringComparison.OrdinalIgnoreCase)
            || !String.Equals(Path.GetFileName(app),"App",StringComparison.OrdinalIgnoreCase)
            || !String.Equals(Path.GetFileName(Path.GetDirectoryName(app)),"FVS371",StringComparison.OrdinalIgnoreCase)
            || new DriveInfo(Path.GetPathRoot(app)).DriveType!=DriveType.Fixed)
            throw new IOException("Invalid installation location.");
        string installed=Path.Combine(app, "FastViewshed.exe");
        string stamp=Path.Combine(app, ".fvs371-install");
        Local(installed);
        Local(stamp);
        Local(Path.Combine(app, ".fvs371-files"));
        if (new FileInfo(stamp).Length>128 ||
            File.ReadAllText(stamp,Encoding.UTF8)!="FastViewshed-Studio-Ultra|3.7.1|x64|v1" ||
            Digest(installed)!=Digest(runningImage))
            throw new IOException("This executable needs its matching installed Fast Viewshed 3.7.1 app.");
        // The licensed application and its startup scripts are fixed at build time.
        // Only the launcher resources change between authorized logo selections.
        string[,] inputs=new string[,] {
            {"Check_Package.bat","79fbfb8685d565878e6855069c7a45acc8ca6679afa666148a3ec9f822966f23"},
            {"FastViewshed_GUI.py","9e1f2c958cf9e37da29f0d2297068b23221e3fa3ef4e81665f1c668761f5f24b"},
            {"Install_Fast_Viewshed.bat","abaa0731986d328116279169f1322a5abda67e5c036dfc79b4dd98f79482abd9"},
            {"Run_Fast_Viewshed.bat","4dcd1a35f55732a36e48f6b0b59522212305d209d092f6db6bd36cf4a61b5bd4"},
            {"VERSION.txt","4e99e7eac21c2b71a97139cacca695d98c93fbd7dd26505f04f5271809ac4b94"},
            {"_Activate_Offline.bat","8b59a3b30848e2d6ff9f4dd4b62814b92341a1435a87a5550a9975e9561896a5"},
            {"_Finalize_Offline.bat","5584068a5a583ed90f7bcd20d62ecc1647351c19fb5ac8ef7b950f75d43ae9d7"},
            {"app_resources.py","f0f9cfd36134fbaf69888a1f10d01ace33d757087be6be55ef4ff0ffc7722eb9"},
            {"desktop_customization.py","81e263171151bb07d092e187bba0b7fdc9ed1872fe1ed4b466382e80b2a67507"},
            {"desktop_workflow.py","18bae45c3845b6eed5e0de9439c92f461f8013b73b0f4b6e491ae4955be7778d"},
            {"device_identity.py","3d54f6bebc76371c07efbdd82b224642a95f4a537e69010ae903c73ce04f9626"},
            {"license_clock.py","02699b5b742d841e1a9321dfee04476fecc1c034f729fb4c4ddb7efa2e766801"},
            {"license_dialog.py","afe9d94193a8dc476c6ac4ab42e91a7c8e4c4e93ec3313e36472b0a325860828"},
            {"licensing.py","3c85e0e0564ce3234f7979a6500157bc240bf190d08e66320f18d29328af1738"},
            {"professional_ui.py","18a738292a3e8ea67ce45e6065668086d124c7f3eecab4793244e4faae241c8c"},
            {"sample_spacing.py","7ed47f1cb223308c908bbeb678f900433224d09cb264aa3215f6dfb004e1a586"},
            {"scripts/install_offline.ps1","520b4186a62eaf979de70211317eed5f6781ed880543cb05ec50484daf194b96"},
            {"scripts/verify_runtime.py","7c53912b6c7fe16928d631588ae183042c138595b37e7b06f9bbeb05ee0496ce"},
            {"studio_splash.py","06ac9a857b203996a9c0da745bb23551f589db106101f91f0d89641392e964ef"},
            {"verify_package.py","1a167659cd2a61b1d7bb29ef88328c4347c3971073bac010c8cac5a29ed603df"},
        };
        for(int i=0;i<inputs.GetLength(0);++i) {
            string path=Path.Combine(app,inputs[i,0]);
            Local(path);
            if (new FileInfo(path).Length>2097152 || Digest(path)!=inputs[i,1])
                throw new IOException("A startup file differs. Reinstall from the verified installer.");
        }
        return app;
    }
    private static int Start(string[] args)
    {
        string root;
        try {
            using(var key=Microsoft.Win32.Registry.CurrentUser.OpenSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra371")) {
                if(key==null)root=ResolveInstallation(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                                      Application.ExecutablePath);
                else {
                    if(Convert.ToString(key.GetValue("DisplayVersion"))!="3.7.1" ||
                       Convert.ToString(key.GetValue("DisplayName"))!="Fast Viewshed Studio Ultra 3.7.1")
                        throw new IOException("Unexpected installation registration.");
                    root=ResolveAt(Convert.ToString(key.GetValue("InstallLocation",null,
                        Microsoft.Win32.RegistryValueOptions.DoNotExpandEnvironmentNames)),Application.ExecutablePath);
                }
            }
        } catch (Exception err) {
            if(args.Length==0)MessageBox.Show("برای اجرای این فایل، نصب معتبر نسخهٔ ۳٫۷٫۱ لازم است.\r\n"+err.Message,
                                    "Fast Viewshed",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
        string logs = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "FastViewshedStudio", "3.7.1", "Logs");
        Directory.CreateDirectory(logs);
        string logPath = Path.Combine(logs, "launcher.log");
        try
        {
            using (StreamWriter log = new StreamWriter(logPath, true, Encoding.UTF8))
            {
                log.AutoFlush = true;
                log.WriteLine(DateTime.Now.ToString("s") + " Starting " + root);
                ProcessStartInfo start = new ProcessStartInfo();
                start.FileName = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "cmd.exe");
                start.Arguments = @"/d /v:off /c .\Run_Fast_Viewshed.bat --launcher";
                start.WorkingDirectory = root;
                start.UseShellExecute = false;
                start.CreateNoWindow = true;
                start.RedirectStandardOutput = true;
                start.RedirectStandardError = true;
                if (args.Length == 2 && args[0] == "--smoke-test")
                    start.EnvironmentVariables["FAST_VIEWSHED_SMOKE_REPORT"] = Path.GetFullPath(args[1]);
                using (Process process = new Process())
                {
                    process.StartInfo = start;
                    process.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e) { if (e.Data != null) lock (log) log.WriteLine(e.Data); };
                    process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) { if (e.Data != null) lock (log) log.WriteLine(e.Data); };
                    process.Start();
                    process.BeginOutputReadLine();
                    process.BeginErrorReadLine();
                    process.WaitForExit();
                    int code = process.ExitCode;
                    if (code != 0) throw new Exception("Fast Viewshed could not start. Exit code: " + code);
                }
            }
            return 0;
        }
        catch (Exception error)
        {
            File.AppendAllText(logPath, error.ToString() + Environment.NewLine, Encoding.UTF8);
            MessageBox.Show("Unable to start Fast Viewshed.\n\n" + error.Message + "\n\nLog: " + logPath,
                            "Fast Viewshed", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
