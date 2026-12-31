using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;


[assembly: System.Reflection.AssemblyProduct("Fast Viewshed Studio Ultra")]
[assembly: System.Reflection.AssemblyVersion("3.7.3.0")]
[assembly: System.Reflection.AssemblyFileVersion("3.7.3.0")]
internal static class FastViewshedLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        bool created;
        using (var running = new System.Threading.Mutex(false, "FastViewshed.StudioUltra.Running", out created)) {
            if(!created) {
                Notify(args,"برنامه باز است یا در حال راه‌اندازی است. پنجرهٔ آن را از نوار وظیفه انتخاب کنید.","The app is starting or already open. Select it on the taskbar.");
                return 3;
            }
            try {
                using(var maintenance=System.Threading.Mutex.OpenExisting("FastViewshed.StudioUltra.Maintenance")) {
                    Notify(args,"نصب یا ترمیم هنوز پایان نیافته است. کمی بعد برنامه را باز کنید.","Wait for installation or repair to finish before opening the app.");return 4;
                }
            } catch(System.Threading.WaitHandleCannotBeOpenedException) {}
            try { return Start(args); }
            catch(Exception) { Notify(args,"راه‌اندازی کامل نشد. نصب‌کننده را باز کنید و «ترمیم» را انتخاب کنید.","The app could not start. Open the installer and choose Repair.");return 1; }
        }
    }

    private static void Notify(string[] args, string message, string translation) {
        if(args.Length!=0)return;
        bool english=false;
        try {
            string pref=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                     "FastViewshedStudio","Display","language.txt");
            Local(pref);
            english=new FileInfo(pref).Length<=16 && File.ReadAllText(pref,Encoding.UTF8).Trim()=="en";
        } catch(Exception) {}
        MessageBox.Show(english?translation:message,"Fast Viewshed Studio Ultra",MessageBoxButtons.OK,
            MessageBoxIcon.Information,MessageBoxDefaultButton.Button1,english?(MessageBoxOptions)0:MessageBoxOptions.RightAlign|MessageBoxOptions.RtlReading);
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
            throw new IOException("This executable needs its matching installed Fast Viewshed 3.7.3 app.");
        // The licensed application and its startup scripts are fixed at build time.
        // Only the launcher resources change between authorized logo selections.
        string[,] inputs=new string[,] {
            {"BUILD.json","77e672fa8fc00d65d1907322e0eafc59095567d22a987127451f1c3e787ebba2"},
            {"Check_Package.bat","79fbfb8685d565878e6855069c7a45acc8ca6679afa666148a3ec9f822966f23"},
            {"DEPENDENCIES.json","e4d210b6c502d9642601deaa0962f865fbf950ca16df1d75042b7a17f395be1e"},
            {"FastViewshed_GUI.py","2a0f332703261d0cc9bf4dd5bb3a50f2f537e34e2f18d890c3fb906f9c120c7d"},
            {"Install_Fast_Viewshed.bat","abaa0731986d328116279169f1322a5abda67e5c036dfc79b4dd98f79482abd9"},
            {"RUNTIME_MANIFEST.json","159c1464360629dbf63df73a1074afcbc882a579cc61dc4e005e464b62955d09"},
            {"Run_Fast_Viewshed.bat","dbd6a06466dbd07d5b468bcbf1bbeaab224b9585e38c80591e76f7c1ebadf22e"},
            {"VERSION.txt","c5c590b00cd6c1d7a69736ea08aa29cdd07d75eae430122c5b6651d299368c49"},
            {"_Activate_Offline.bat","16560af71f804b9a96528a5c4e4dbeda20cbd446f31e5b9f764e67180b7472b2"},
            {"_Finalize_Offline.bat","5584068a5a583ed90f7bcd20d62ecc1647351c19fb5ac8ef7b950f75d43ae9d7"},
            {"app_resources.py","f0f9cfd36134fbaf69888a1f10d01ace33d757087be6be55ef4ff0ffc7722eb9"},
            {"desktop_customization.py","2c22df3bdd03a55830d2c5b06f75583a6caf89b774155491f6bdcb32d5beae2a"},
            {"desktop_workflow.py","18bae45c3845b6eed5e0de9439c92f461f8013b73b0f4b6e491ae4955be7778d"},
            {"device_identity.py","3d54f6bebc76371c07efbdd82b224642a95f4a537e69010ae903c73ce04f9626"},
            {"fonts/Inter-OFL.txt","5b9321a4298cfeb6b34354164a1c3afc3db114569984c502b9b35d988fd58c57"},
            {"fonts/Inter.ttf","29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031"},
            {"fonts/Vazirmatn-OFL.txt","17e355067c8284f47743a1ee3b1ef7ff684ff0601eda357f9353b10b3016ab31"},
            {"fonts/Vazirmatn.ttf","696249a2c74b39ffdef55de4df2809c5b639d3ff80d618d8160a095d2fd49dca"},
            {"license_clock.py","02699b5b742d841e1a9321dfee04476fecc1c034f729fb4c4ddb7efa2e766801"},
            {"license_dialog.py","595279298170e34e49fcd3fcaed51d6be0f290beb74bbe7444ec3600c664d23b"},
            {"licensing.py","dd0f44cab9d6024f3173557b88b764a0ce132eea49cd15131efec07652847abf"},
            {"professional_ui.py","04d365eeb591d226d76b8454716ffcc4d281e8407ed3014ea8706ca385f188e4"},
            {"sample_spacing.py","7ed47f1cb223308c908bbeb678f900433224d09cb264aa3215f6dfb004e1a586"},
            {"scripts/install_offline.ps1","fcdbcf7dfece9586a73a8187a50a7ff5280a5b3efcf91066f8baa3207a66c6da"},
            {"scripts/verify_runtime.py","7c53912b6c7fe16928d631588ae183042c138595b37e7b06f9bbeb05ee0496ce"},
            {"studio_language.py","6fe41231b6851cf414c7b7c2f322547882f58b4e90d48e1d457beae4039be662"},
            {"studio_profile.py","cd1b669ac239d6bcb3595cc16f5e94c8804e60a87ff32c47dcc498ae8b9a52c0"},
            {"studio_splash.py","ca59b9aecb89c236b0f0b834650b442a5d5b9ffce7359d888da0860620e7a3e1"},
            {"verify_package.py","9a0a48aeb2a67599b723f48698dc758c9cad5eec926e1dcb370353ecb1e5dfce"},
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
           !Object.Equals(installed["version"],"3.7.3") ||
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
                    if(Convert.ToString(key.GetValue("DisplayVersion"))!="3.7.3" ||
                       Convert.ToString(key.GetValue("DisplayName"))!="Fast Viewshed Studio Ultra")
                        throw new IOException("Unexpected installation registration.");
                    root=ResolveAt(Convert.ToString(key.GetValue("InstallLocation",null,
                        Microsoft.Win32.RegistryValueOptions.DoNotExpandEnvironmentNames)),Application.ExecutablePath);
                }
            }
            Ready(root);
        } catch (Exception) {
            Notify(args,"نسخهٔ نصب‌شده پیدا نشد یا فایل‌های آن تغییر کرده‌اند. برای ترمیم از نصب‌کنندهٔ اصلی همین نسخه استفاده کنید.","Installed files are missing or have changed. Use the original installer to repair this version.");
            return 1;
        }
        string logs=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FastViewshedStudio","Logs");
        Directory.CreateDirectory(logs);
        string logPath=Path.Combine(logs,"launcher.log");
        try {
            using (StreamWriter log = new StreamWriter(logPath, false, Encoding.UTF8))
            {
                log.AutoFlush = true;
                log.WriteLine(DateTime.Now.ToString("s") + " Starting Fast Viewshed Studio Ultra 3.7.3");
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
                        if(code!=10)Notify(args,"محیط اجرای آفلاین آماده نیست. نصب‌کنندهٔ اصلی را برای ترمیم اجرا کنید.","The offline runtime is unavailable. Run the original installer to repair it.");
                        return 1;
                    }
                }
            }
            return 0;
        }
        catch (Exception) {
            Notify(args,"برنامه باز نشد. فضای خالی و دسترسی حساب ویندوز را بررسی کنید.","Unable to open the app. Check available space and Windows account permissions.");
            return 1;
        }
    }
}
