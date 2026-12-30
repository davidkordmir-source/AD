using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;


[assembly: System.Reflection.AssemblyProduct("Fast Viewshed Studio Ultra")]
[assembly: System.Reflection.AssemblyVersion("3.7.0.0")]
[assembly: System.Reflection.AssemblyFileVersion("3.7.0.0")]
internal static class FastViewshedLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        using (var running = new System.Threading.Mutex(false, "FastViewshed.Studio370.Running"))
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
        string standard=Path.Combine(local, "Programs", "FVS370");
        string app=Path.Combine(standard.Length<=54?standard:Path.Combine(local,"FVS370"), "App");
        string installed=Path.Combine(app, "FastViewshed.exe");
        string stamp=Path.Combine(app, ".fvs370-install");
        Local(installed);
        Local(stamp);
        Local(Path.Combine(app, ".fvs370-files"));
        if (new FileInfo(stamp).Length>128 ||
            File.ReadAllText(stamp,Encoding.UTF8)!="FastViewshed-Studio-Ultra|3.7.0|x64|v1" ||
            Digest(installed)!=Digest(runningImage))
            throw new IOException("This executable needs its matching installed Fast Viewshed 3.7.0 app.");
        // The licensed application and its startup scripts are fixed at build time.
        // Only the launcher resources change between authorized logo selections.
        string[,] inputs=new string[,] {
            {"Check_Package.bat","79fbfb8685d565878e6855069c7a45acc8ca6679afa666148a3ec9f822966f23"},
            {"FastViewshed_GUI.py","e66825f10e78128da2fd194b83a8b42606b90fe3155128d786a0c1fe6700f226"},
            {"Install_Fast_Viewshed.bat","abaa0731986d328116279169f1322a5abda67e5c036dfc79b4dd98f79482abd9"},
            {"Run_Fast_Viewshed.bat","2bb2c21d0d5f90aa39283941b6b09364cb99bb311c49b4cf7eda1554f0b68ec4"},
            {"VERSION.txt","84746b20a3a72f6ff85a629706e50507c1bd200907456b76dd808a2a5ca0efba"},
            {"_Activate_Offline.bat","8b59a3b30848e2d6ff9f4dd4b62814b92341a1435a87a5550a9975e9561896a5"},
            {"_Finalize_Offline.bat","5584068a5a583ed90f7bcd20d62ecc1647351c19fb5ac8ef7b950f75d43ae9d7"},
            {"app_resources.py","f0f9cfd36134fbaf69888a1f10d01ace33d757087be6be55ef4ff0ffc7722eb9"},
            {"desktop_customization.py","81e263171151bb07d092e187bba0b7fdc9ed1872fe1ed4b466382e80b2a67507"},
            {"desktop_workflow.py","18bae45c3845b6eed5e0de9439c92f461f8013b73b0f4b6e491ae4955be7778d"},
            {"device_identity.py","3d54f6bebc76371c07efbdd82b224642a95f4a537e69010ae903c73ce04f9626"},
            {"license_clock.py","02699b5b742d841e1a9321dfee04476fecc1c034f729fb4c4ddb7efa2e766801"},
            {"license_dialog.py","68d6dddc7110095266eb08afe283b09d20f363da86aa9979c9e30bcd480b8638"},
            {"licensing.py","dcefd38a182e7700bd921489df32f15a72936d2068bd41261ad735b79fc179b8"},
            {"professional_ui.py","0bdcfe27c199a354bf7721fa73a8e700598742e669da1b4cd5041346ea166332"},
            {"sample_spacing.py","7ed47f1cb223308c908bbeb678f900433224d09cb264aa3215f6dfb004e1a586"},
            {"scripts/install_offline.ps1","520b4186a62eaf979de70211317eed5f6781ed880543cb05ec50484daf194b96"},
            {"scripts/verify_runtime.py","7c53912b6c7fe16928d631588ae183042c138595b37e7b06f9bbeb05ee0496ce"},
            {"studio_splash.py","a3f947cdf7bcbd7d3cb8c8da27ccdfb6c931e2a4e4e09485ac0964ba85de9f8b"},
            {"verify_package.py","adec8d2ce04ea4b41fdc2a3275a5283f112032590b6458152cfef10e4037b9ab"},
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
            root=ResolveInstallation(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                     Application.ExecutablePath);
        } catch (Exception err) {
            if(args.Length==0)MessageBox.Show("برای اجرای این فایل، نصب معتبر نسخهٔ ۳٫۷٫۰ لازم است.\r\n"+err.Message,
                                    "Fast Viewshed",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
        string logs = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "FastViewshedStudio", "3.7.0", "Logs");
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
