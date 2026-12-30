using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32;

namespace Studio370 {
    internal static class Platform {
        const string Uninstall = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra370";
        static string Programs { get { return Environment.GetFolderPath(Environment.SpecialFolder.Programs); } }
        static string Desktop { get { return Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory); } }
        static string PowerShell { get { return Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"); } }
        static string ShellArguments(string app, string action) {
            return "-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File " +
                Product.Quote(Path.Combine(app, "Manage.ps1")) + " -Action " + action;
        }
        public static void CheckNotRunning() {
            foreach (string name in new[] { "FastViewshed.Desktop.Running", "FastViewshed.Studio370.Running" }) {
                try {
                    using (var gate = Mutex.OpenExisting(name)) {
                        throw new InvalidOperationException("Close Fast Viewshed before continuing.");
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
            info.EnvironmentVariables["PROJ_NETWORK"] = "OFF";
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("PYTHONPATH");
            using (var proc = Process.Start(info)) {
                proc.WaitForExit();
                Product.Check(proc.ExitCode == 0, "Offline validation failed. See the installation log in the retained program folder.");
            }
        }
        public static void Initialize(string app) {
            Run(app, @".\Install_Fast_Viewshed.bat --quiet");
            Run(app, @".\Check_Package.bat");
            Product.Check(File.Exists(Path.Combine(app, "runtime_offline", ".offline-ready.json")) &&
                          File.Exists(Path.Combine(app, "RUNTIME_READY.json")), "Offline runtime is not ready.");
        }

        static object Com(object obj, string property, BindingFlags flags, params object[] args) {
            return obj.GetType().InvokeMember(property, flags, null, obj, args);
        }
        static string Shortcut(string folder, string suffix) {
            return Path.Combine(folder, Product.Name + suffix + ".lnk");
        }
        static string[] Links() {
            return new[] { Shortcut(Programs, ""), Shortcut(Programs, " - Restore"), Shortcut(Desktop, "") };
        }
        static string Target(string app, int index) {
            return index == 1 ? PowerShell : Path.Combine(app, "FastViewshed.exe");
        }
        static bool Ours(string file, string app, int index) {
            if (!File.Exists(file) || Product.Reparse(file)) return false;
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            try {
                object link = Com(shell, "CreateShortcut", BindingFlags.InvokeMethod, file);
                try {
                    var path = Convert.ToString(Com(link, "TargetPath", BindingFlags.GetProperty));
                    var args = Convert.ToString(Com(link, "Arguments", BindingFlags.GetProperty));
                    return String.Equals(path, Target(app, index), StringComparison.OrdinalIgnoreCase) &&
                           args == (index == 1 ? ShellArguments(app, "Restore") : "");
                } finally { Marshal.FinalReleaseComObject(link); }
            } finally { Marshal.FinalReleaseComObject(shell); }
        }
        static void Link(string file, string app, int index) {
            if (File.Exists(file)) {
                Product.Check(Ours(file, app, index), "A different shortcut uses this name. It was not overwritten.");
                return;
            }
            Product.Check(!String.IsNullOrEmpty(Path.GetDirectoryName(file)), "Missing Windows shell folder.");
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            try {
                object link = Com(shell, "CreateShortcut", BindingFlags.InvokeMethod, file);
                try {
                    Com(link, "TargetPath", BindingFlags.SetProperty, Target(app, index));
                    if (index == 1) Com(link, "Arguments", BindingFlags.SetProperty, ShellArguments(app, "Restore"));
                    Com(link, "WorkingDirectory", BindingFlags.SetProperty, index == 1 ? Product.Root : app);
                    Com(link, "IconLocation", BindingFlags.SetProperty, Path.Combine(app, "assets", "aircraft.ico") + ",0");
                    Com(link, "Save", BindingFlags.InvokeMethod);
                } finally { Marshal.FinalReleaseComObject(link); }
            } finally { Marshal.FinalReleaseComObject(shell); }
        }
        public static void Register(string app, bool desktop) {
            var created = new List<string>();
            bool existing;
            using (var old = Registry.CurrentUser.OpenSubKey(Uninstall)) {
                existing = old != null;
                Product.Check(!existing || String.Equals(old.GetValue("InstallLocation") as string, app,
                    StringComparison.OrdinalIgnoreCase), "An unrelated uninstall registration is present.");
            }
            try {
                string[] files = Links();
                for (int i = 0; i < (desktop ? 3 : 2); i++) {
                    if (!File.Exists(files[i])) created.Add(files[i]);
                    Link(files[i], app, i);
                }
                if (!existing) using (var key = Registry.CurrentUser.CreateSubKey(Uninstall)) {
                    key.SetValue("InstallLocation", app);
                    key.SetValue("DisplayName", Product.Name);
                    key.SetValue("Publisher", "Fast Viewshed");
                    key.SetValue("DisplayVersion", "3.7.0");
                    key.SetValue("DisplayIcon", Path.Combine(app, "FastViewshed.exe"));
                    key.SetValue("UninstallString", Product.Quote(PowerShell) + " " + ShellArguments(app, "Uninstall"));
                    key.SetValue("QuietUninstallString", Product.Quote(PowerShell) + " " + ShellArguments(app, "Uninstall") + " -Quiet");
                    key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                    key.SetValue("EstimatedSize", 2250000, RegistryValueKind.DWord);
                }
            } catch {
                foreach (string path in created) if (File.Exists(path)) File.Delete(path);
                if (!existing) Registry.CurrentUser.DeleteSubKey(Uninstall, false);
                throw;
            }
        }
        public static void Unregister(string app) {
            string[] files = Links();
            using (var old = Registry.CurrentUser.OpenSubKey(Uninstall)) {
                Product.Check(old == null || String.Equals(old.GetValue("InstallLocation") as string, app,
                  StringComparison.OrdinalIgnoreCase), "Foreign uninstall registration detected.");
            }
            for (int i = 0; i < files.Length; i++) {
                if (Ours(files[i], app, i)) File.Delete(files[i]);
            }
            Registry.CurrentUser.DeleteSubKey(Uninstall, false);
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
