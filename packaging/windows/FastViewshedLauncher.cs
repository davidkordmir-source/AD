using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;


[assembly: System.Reflection.AssemblyProduct("Fast Viewshed Studio Ultra")]
[assembly: System.Reflection.AssemblyVersion("3.7.2.0")]
[assembly: System.Reflection.AssemblyFileVersion("3.7.2.0")]
internal static class FastViewshedLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        bool created;
        using (var running = new System.Threading.Mutex(false, "FastViewshed.StudioUltra.Running", out created)) {
            if(!created) {
                Notify(args,"برنامه باز است یا در حال راه‌اندازی است. پنجرهٔ آن را از نوار وظیفه انتخاب کنید.");
                return 3;
            }
            try {
                using(var maintenance=System.Threading.Mutex.OpenExisting("FastViewshed.StudioUltra.Maintenance")) {
                    Notify(args,"نصب یا ترمیم هنوز پایان نیافته است. کمی بعد برنامه را باز کنید.");return 4;
                }
            } catch(System.Threading.WaitHandleCannotBeOpenedException) {}
            try { return Start(args); }
            catch(Exception) { Notify(args,"راه‌اندازی کامل نشد. نصب‌کننده را باز کنید و «ترمیم» را انتخاب کنید.");return 1; }
        }
    }

    private static void Notify(string[] args, string message) {
        if(args.Length==0)MessageBox.Show(message,"Fast Viewshed Studio Ultra",MessageBoxButtons.OK,
            MessageBoxIcon.Information,MessageBoxDefaultButton.Button1,MessageBoxOptions.RightAlign|MessageBoxOptions.RtlReading);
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
        string standard=Path.Combine(local, "Programs", "FVSStudio");
        string app=Path.Combine(standard.Length<=54?standard:Path.Combine(local,"FVSStudio"), "App");
        return ResolveAt(app,runningImage);
    }
    // A custom location is a candidate, never a command. Require the exact
    // managed child, a local drive and the same bytes as this running EXE.
    internal static string ResolveAt(string app,string runningImage)
    {
        if(String.IsNullOrWhiteSpace(app) || !Path.IsPathRooted(app) || app.StartsWith(@"\\",StringComparison.Ordinal)
            || !String.Equals(app,Path.GetFullPath(app),StringComparison.OrdinalIgnoreCase)
            || !String.Equals(Path.GetFileName(app),"App",StringComparison.OrdinalIgnoreCase)
            || !String.Equals(Path.GetFileName(Path.GetDirectoryName(app)),"FVSStudio",StringComparison.OrdinalIgnoreCase)
            || new DriveInfo(Path.GetPathRoot(app)).DriveType!=DriveType.Fixed)
            throw new IOException("Invalid installation location.");
        string installed=Path.Combine(app, "FastViewshed.exe");
        string stamp=Path.Combine(app, ".fvs-install");
        Local(installed);
        Local(stamp);
        Local(Path.Combine(app, ".fvs-files"));
        if (new FileInfo(stamp).Length>128 ||
            File.ReadAllText(stamp,Encoding.UTF8)!="FastViewshed-Studio-Ultra|stable|x64|v2" ||
            Digest(installed)!=Digest(runningImage))
            throw new IOException("This executable needs its matching installed Fast Viewshed 3.7.2 app.");
        // The licensed application and its startup scripts are fixed at build time.
        // Only the launcher resources change between authorized logo selections.
        string[,] inputs=new string[,] {
            {"BUILD.json","f8be1a81e32cb8316bd63aa5ca13c642df959756a6940d03b309f0b448eaeb91"},
            {"Check_Package.bat","79fbfb8685d565878e6855069c7a45acc8ca6679afa666148a3ec9f822966f23"},
            {"DEPENDENCIES.json","e4d210b6c502d9642601deaa0962f865fbf950ca16df1d75042b7a17f395be1e"},
            {"FastViewshed_GUI.py","b81bb36aa32bcba42d39f1963b966f565b2523034e5a21791d651bc95e9fe925"},
            {"Install_Fast_Viewshed.bat","abaa0731986d328116279169f1322a5abda67e5c036dfc79b4dd98f79482abd9"},
            {"RUNTIME_MANIFEST.json","0b20ed05018719203bbfe92b26e59b59fae39d32c260603dd3bb8a13c3e6a612"},
            {"Run_Fast_Viewshed.bat","dbd6a06466dbd07d5b468bcbf1bbeaab224b9585e38c80591e76f7c1ebadf22e"},
            {"VERSION.txt","c6985d515b3473f1ea6ec6306d74ea3cb913b64740172689a8e2b1edde3ec9fc"},
            {"_Activate_Offline.bat","8b59a3b30848e2d6ff9f4dd4b62814b92341a1435a87a5550a9975e9561896a5"},
            {"_Finalize_Offline.bat","5584068a5a583ed90f7bcd20d62ecc1647351c19fb5ac8ef7b950f75d43ae9d7"},
            {"app_resources.py","f0f9cfd36134fbaf69888a1f10d01ace33d757087be6be55ef4ff0ffc7722eb9"},
            {"desktop_customization.py","6c7ea60c7555ca6208c23498acc1311c62ceebde36fb4528b9645c967fb2e82b"},
            {"desktop_workflow.py","18bae45c3845b6eed5e0de9439c92f461f8013b73b0f4b6e491ae4955be7778d"},
            {"device_identity.py","3d54f6bebc76371c07efbdd82b224642a95f4a537e69010ae903c73ce04f9626"},
            {"license_clock.py","02699b5b742d841e1a9321dfee04476fecc1c034f729fb4c4ddb7efa2e766801"},
            {"license_dialog.py","37e9ad1eff3faf62fd7c624cbea5a9e995af20d50a7e158523ff8d00b9ed8ec8"},
            {"licensing.py","dd0f44cab9d6024f3173557b88b764a0ce132eea49cd15131efec07652847abf"},
            {"professional_ui.py","f014e1578d27d76708795d2e85e4fa93c67dca0f851b3a8a0cf7e2a75faffcfb"},
            {"sample_spacing.py","7ed47f1cb223308c908bbeb678f900433224d09cb264aa3215f6dfb004e1a586"},
            {"scripts/install_offline.ps1","ed20f624c647b017601ed0601faa5bc3c6c641551cc3e542aa49d23cc0e57eb0"},
            {"scripts/verify_runtime.py","7c53912b6c7fe16928d631588ae183042c138595b37e7b06f9bbeb05ee0496ce"},
            {"studio_profile.py","62ecffcbcf9e3290dab6d42f701f99af0ecd29a8da7e0f3edc61774882943a8f"},
            {"studio_splash.py","5ee801d4e3db50ef7fd9741b864bf838e520f33c2db60b4b55194702198ad001"},
            {"verify_package.py","e2db62d4527cb4931000e834e0193e27fca4fc6be16c0779b42aea3d6e758520"},
        };
        for(int i=0;i<inputs.GetLength(0);++i) {
            string path=Path.Combine(app,inputs[i,0]);
            Local(path);
            if (new FileInfo(path).Length>2097152 || Digest(path)!=inputs[i,1])
                throw new IOException("A startup file differs. Reinstall from the verified installer.");
        }
        return app;
    }
    // Check the small readiness markers and only the runtime entry points at startup.
    // Full validation belongs to Setup so launch does not re-extract the runtime.
    private static System.Collections.Generic.Dictionary<string,object> Marker(string file) {
        Local(file);
        if(new FileInfo(file).Length>32768)throw new IOException();
        return new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<
            System.Collections.Generic.Dictionary<string,object>>(File.ReadAllText(file,Encoding.UTF8));
    }
    private static void Ready(string app) {
        string runtime=Path.Combine(app,"runtime_offline");
        var ready=Marker(Path.Combine(app,"RUNTIME_READY.json"));
        var installed=Marker(Path.Combine(runtime,".offline-ready.json"));
        if(!Object.Equals(ready["status"],"passed") || !Object.Equals(ready["runtime_prerequisites"],true) ||
           !Object.Equals(installed["version"],"3.7.2") ||
           !Object.Equals(installed["sha256"],"84a3990ce3075c79a257f829defda063a23338bc57ceca78641c53ad45f39b38") ||
           !String.Equals(Convert.ToString(installed["path"]),runtime,StringComparison.OrdinalIgnoreCase))
            throw new IOException();
        var expected=new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase) {
            "runtime_offline/pythonw.exe","runtime_offline/python.exe","runtime_offline/Scripts/activate.bat"
        };
        string inventory=Path.Combine(app,".fvs-files");
        if(new FileInfo(inventory).Length>16000000)throw new IOException();
        foreach(var line in File.ReadLines(inventory,Encoding.UTF8)) {
            if(line.Length<=65 || line[64]!='\t')continue;
            string name=line.Substring(65);
            if(!expected.Remove(name))continue;
            string file=Path.Combine(app,name);
            Local(file);
            if(new FileInfo(file).Length>33554432 || Digest(file)!=line.Substring(0,64))throw new IOException();
            if(expected.Count==0)return;
        }
        throw new IOException();
    }
    private static int Start(string[] args)
    {
        string root;
        try {
            using(var key=Microsoft.Win32.Registry.CurrentUser.OpenSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra")) {
                if(key==null)root=ResolveInstallation(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                                      Application.ExecutablePath);
                else {
                    if(Convert.ToString(key.GetValue("DisplayVersion"))!="3.7.2" ||
                       Convert.ToString(key.GetValue("DisplayName"))!="Fast Viewshed Studio Ultra")
                        throw new IOException("Unexpected installation registration.");
                    root=ResolveAt(Convert.ToString(key.GetValue("InstallLocation",null,
                        Microsoft.Win32.RegistryValueOptions.DoNotExpandEnvironmentNames)),Application.ExecutablePath);
                }
            }
            Ready(root);
        } catch (Exception) {
            Notify(args,"نسخهٔ نصب‌شده پیدا نشد یا فایل‌های آن تغییر کرده‌اند. برای ترمیم از نصب‌کنندهٔ اصلی همین نسخه استفاده کنید.");
            return 1;
        }
        string logs=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FastViewshedStudio","Logs");
        Directory.CreateDirectory(logs);
        string logPath=Path.Combine(logs,"launcher.log");
        try {
            using (StreamWriter log = new StreamWriter(logPath, false, Encoding.UTF8))
            {
                log.AutoFlush = true;
                log.WriteLine(DateTime.Now.ToString("s") + " Starting Fast Viewshed Studio Ultra 3.7.2");
                ProcessStartInfo start = new ProcessStartInfo();
                start.FileName = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "cmd.exe");
                start.Arguments = @"/d /v:off /c .\Run_Fast_Viewshed.bat --launcher";
                start.WorkingDirectory = root;
                start.UseShellExecute = false;
                start.CreateNoWindow = true;
                start.EnvironmentVariables.Remove("FAST_VIEWSHED_SMOKE_REPORT");
                start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
                if (args.Length == 2 && args[0] == "--smoke-test")
                    start.EnvironmentVariables["FAST_VIEWSHED_SMOKE_REPORT"] = Path.GetFullPath(args[1]);
                using (Process process = new Process())
                {
                    process.StartInfo = start;
                    process.Start();
                    process.WaitForExit();
                    int code = process.ExitCode;
                    log.WriteLine("Exit code "+code);
                    if(code!=0) {
                        if(code!=10)Notify(args,"محیط اجرای آفلاین آماده نیست. نصب‌کنندهٔ اصلی را برای ترمیم اجرا کنید.");
                        return 1;
                    }
                }
            }
            return 0;
        }
        catch (Exception) {
            Notify(args,"برنامه باز نشد. فضای خالی و دسترسی حساب ویندوز را بررسی کنید.");
            return 1;
        }
    }
}
