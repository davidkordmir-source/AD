// Fast Viewshed Studio Ultra. Packaging code only. .NET Framework 4.7.2+.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

[assembly: AssemblyTitle("Fast Viewshed Studio Ultra")]
[assembly: AssemblyProduct("Fast Viewshed Studio Ultra")]
[assembly: AssemblyVersion("3.7.4.0")]
[assembly: AssemblyFileVersion("3.7.4.0")]

namespace Studio {
    // This one local display setting is shared by the owner tools, setup and Qt.
    // No key, activation store, project file or registry data is involved.
    internal static class DisplayLanguage {
        static readonly string Folder = Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "FastViewshedStudio", "Display");
        static readonly string Preference = Path.Combine(Folder, "language.txt");
        internal static bool English { get; private set; }
        static DisplayLanguage() {
            try {
                Product.LocalOnly(Preference);
                if (File.Exists(Preference) && !Product.Reparse(Preference))
                    English = Product.Utf8.GetString(Product.ReadSmall(Preference, 16)).Trim('\uFEFF','\n','\r',' ')=="en";
            } catch (Exception) { English=false; }
        }
        internal static string Pick(string fa, string en) { return English ? en : fa; }
        internal static bool Select(bool english) {
            string temp=Path.Combine(Folder, "display-"+Guid.NewGuid().ToString("N")+".tmp");
            try {
                Product.LocalOnly(Preference);
                Directory.CreateDirectory(Folder);
                Product.LocalOnly(Preference);
                Product.WriteNew(temp, Product.Utf8.GetBytes(english?"en":"fa"));
                if(File.Exists(Preference)) {
                    if(Product.Reparse(Preference))return false;
                    File.Replace(temp,Preference,null);
                } else File.Move(temp,Preference);
                English=english;
                return true;
            } catch(Exception) { return false; }
            finally { try { if(File.Exists(temp))File.Delete(temp); } catch(Exception) {} }
        }
    }
    internal static class Product {
        public const string Name = "Fast Viewshed Studio Ultra";
        public const string Version = "3.7.4";
        public const string HomeName = "FVSStudio";
        public const string AppId = "FastViewshed.Studio.Ultra";
        public const string SetupName = "FastViewshed-Setup.exe";
        public const string RuntimeHash = "84a3990ce3075c79a257f829defda063a23338bc57ceca78641c53ad45f39b38";
        public const string Stamp = "FastViewshed-Studio-Ultra|stable|x64|v2";
        public const string StampFile = ".fvs-install";
        public const string Prefix = "FVSStudio-";
        public static readonly Encoding Utf8 = new UTF8Encoding(false, true);
        public static readonly bool Windows = Environment.OSVersion.Platform == PlatformID.Win32NT;
        public static readonly string Root = DefaultRoot();
        static string DefaultRoot() {
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string standard = Path.Combine(local, "Programs", HomeName);
            return standard.Length <= 54 ? standard : Path.Combine(local, HomeName);
        }
        public static string Token() {
            return DateTime.UtcNow.ToString("yyyyMMddHHmmssfff", System.Globalization.CultureInfo.InvariantCulture) + "-" + Guid.NewGuid().ToString("N").Substring(0, 5);
        }
        public static void Check(bool ok, string error) {
            if (!ok) throw new InvalidDataException(error);
        }
        public static void RequireHost() {
            Check(Windows && Environment.Is64BitOperatingSystem && Environment.Is64BitProcess,
                  "Windows x64 is required.");
            using (var k = Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion")) {
                int build;
                Check(k != null && Int32.TryParse(Convert.ToString(k.GetValue("CurrentBuildNumber")), out build)
                      && build >= 17763, "Windows 10 version 1809 or newer (x64) is required.");
            }
        }
        public static string Hex(byte[] data) {
            return BitConverter.ToString(data).Replace("-", "").ToLowerInvariant();
        }
        public static string Hash(Stream stream) {
            using (var sha = SHA256.Create()) return Hex(sha.ComputeHash(stream));
        }
        public static string Hash(string path) {
            using (var stream = File.OpenRead(path)) return Hash(stream);
        }
        public static string Hash(byte[] bytes) {
            using (var s = new MemoryStream(bytes, false)) return Hash(s);
        }
        public static string Quote(string s) {
            Check(!s.Contains("\"") && !s.Contains("\r") && !s.Contains("\n"), "Unsafe file name.");
            return "\"" + s + "\"";
        }
        public static bool Reparse(string path) {
            return (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;
        }
        public static void LocalOnly(string path) {
            var full = Path.GetFullPath(path);
            Check(!full.StartsWith(@"\\", StringComparison.Ordinal), "Choose a local disk.");
            var d = new DirectoryInfo(full);
            while (d != null) {
                if (d.Exists || File.Exists(d.FullName))
                    Check(!Reparse(d.FullName), "Links or junctions are not allowed in build or installation paths.");
                d = d.Parent;
            }
        }
        public static string Relative(string name) {
            Check(!String.IsNullOrEmpty(name) && name.Length <= 200 &&
                  !Regex.IsMatch(name, @"[\\:\x00-\x1f*?""<>|]"), "Unsafe path in package.");
            foreach (string part in name.Split('/')) {
                Check(part.Length > 0 && part != "." && part != ".." && !part.EndsWith(".") && !part.EndsWith(" ")
                      && !Regex.IsMatch(part, @"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$",
                                      RegexOptions.IgnoreCase | RegexOptions.CultureInvariant), "Unsafe path in package.");
            }
            return name.Replace('/', Path.DirectorySeparatorChar);
        }
        public static byte[] ReadSmall(string file, int maximum) {
            LocalOnly(file);
            var info = new FileInfo(file);
            Check(info.Exists && info.Length > 0 && info.Length <= maximum, "Missing or invalid input: " + info.Name);
            return File.ReadAllBytes(file);
        }
        public static void WriteNew(string path, byte[] bytes) {
            using (var dst = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None)) {
                dst.Write(bytes, 0, bytes.Length);
                dst.Flush(true);
            }
        }
        public static void Unpack(Stream zip, string folder) {
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            using (var archive = new ZipArchive(zip, ZipArchiveMode.Read, true)) {
                long total = 0;
                foreach (var member in archive.Entries) {
                    var path = Relative(member.FullName);
                    Check(seen.Add(path) && member.Length >= 0 && member.Length <= 600000000L
                          && (total += member.Length) <= 710000000L && seen.Count <= 1000, "Invalid archive inventory.");
                    var target = Path.Combine(folder, path);
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    LocalOnly(target);
                    using (var src = member.Open())
                    using (var dst = new FileStream(target, FileMode.CreateNew, FileAccess.Write, FileShare.None)) {
                        src.CopyTo(dst, 1024 * 1024);
                        Check(dst.Length == member.Length, "Incomplete extraction of " + member.Name);
                    }
                }
            }
        }
        public static void NoLinks(string path) {
            var dirs = new Stack<string>();
            dirs.Push(path);
            while (dirs.Count > 0) {
                var current = dirs.Pop();
                Check(!Reparse(current), "Refusing to modify a junction.");
                foreach (var item in Directory.EnumerateFileSystemEntries(current)) {
                    var flags = File.GetAttributes(item);
                    Check((flags & FileAttributes.ReparsePoint) == 0, "Link found in program files. Nothing removed.");
                    if ((flags & FileAttributes.Directory) != 0) dirs.Push(item);
                }
            }
        }
        // The last read of an EXE does not guarantee that Windows has released
        // every handle. Retry only transient local access/sharing errors. Never
        // change ACLs, delete the destination or fall back to a partial copy.
        static void WaitForRelease(Action action) {
            int delay=75;
            for(int attempt=0;;++attempt) {
                try { action(); return; }
                catch(Exception problem) {
                    int code=problem.HResult & 0xffff;
                    if(!Windows || attempt>=13 ||
                       !(problem is IOException || problem is UnauthorizedAccessException) ||
                       !(code==5 || code==32 || code==33 || code==145))throw;
                }
                Thread.Sleep(delay);
                delay=Math.Min(delay*2,750);
            }
        }
        public static void MoveFolder(string source,string target) {
            WaitForRelease(delegate {
                LocalOnly(source);
                LocalOnly(target);
                Check(Directory.Exists(source) && !Directory.Exists(target) && !File.Exists(target),
                      "پوشهٔ مبدأ در دسترس نیست یا مقصد از قبل وجود دارد. فایلی جایگزین نشد.");
                Directory.Move(source,target);
            });
        }
        public static void CommitFile(string ready,string output) {
            WaitForRelease(delegate {
                LocalOnly(ready);
                LocalOnly(output);
                File.Move(ready,output);
            });
        }
        // Never rename a directory that Windows has just used to execute Setup.
        // Hold the new image exclusively until it has been read back and hashed.
        // Reserve a new destination, then commit the EXE with one same-volume
        // file rename. A failed check can never expose a partial EXE in Output.
        public static void DeliverSetup(string input,string hash,string session,string final) {
            LocalOnly(input);
            LocalOnly(session);
            LocalOnly(final);
            Check(Regex.IsMatch(hash,"^[0-9a-f]{64}$"),"Invalid Setup digest.");
            string delivery=Path.Combine(session,"Delivery");
            string reservation=Path.Combine(session,"Reservation");
            Check(!Directory.Exists(delivery) && !Directory.Exists(reservation) &&
                  !Directory.Exists(final) && !File.Exists(final),"A build destination already exists.");
            Directory.CreateDirectory(delivery);
            string ready=Path.Combine(delivery,SetupName);
            string output=Path.Combine(final,SetupName);
            using(var src=File.OpenRead(input))
            using(var copy=new FileStream(ready,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)) {
                src.CopyTo(copy,1048576);
                copy.Flush(true);
                copy.Position=0;
                Check(copy.Length==src.Length && copy.Length>0 && Hash(copy)==hash,
                      "کپی مشتری با نسخهٔ بررسی‌شده یکسان نیست. خروجی منتشر نشد.");
            }
            byte[] stamp=Utf8.GetBytes(hash+"  "+SetupName+"\r\n");
            Directory.CreateDirectory(reservation);
            WriteNew(Path.Combine(reservation,SetupName+".sha256"),stamp);
            MoveFolder(reservation,final);
            try {
                CommitFile(ready,output);
            } catch {
                // The only artifact we may remove is this invocation's unchanged receipt.
                string receipt=output+".sha256";
                LocalOnly(receipt);
                if(!File.Exists(output) && File.Exists(receipt) && Hash(receipt)==Hash(stamp)) {
                    File.Delete(receipt);
                    if(Directory.GetFileSystemEntries(final).Length==0)Directory.Delete(final,false);
                }
                throw;
            }
        }
        public static void CleanTemporary(string path) {
            WaitForRelease(delegate {
                if (Directory.Exists(path)) {
                    LocalOnly(path);
                    NoLinks(path);
                    Directory.Delete(path, true);
                }
            });
        }
        public static void FreeSpace(string path, long required) {
            long available;
            if (Windows) {
                available = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(path))).AvailableFreeSpace;
            } else {
                // In a container Mono's DriveInfo may not expose the workspace mount.
                var info = new ProcessStartInfo("/bin/df","-Pk -- " + Quote(Path.GetFullPath(path))) {
                    UseShellExecute=false, RedirectStandardOutput=true
                };
                using (var proc = Process.Start(info)) {
                    var lines = proc.StandardOutput.ReadToEnd().Trim().Split('\n');
                    proc.WaitForExit();
                    Check(proc.ExitCode == 0 && lines.Length >= 2, "Cannot check destination free space.");
                    var fields = Regex.Split(lines[lines.Length-1],@"\s+");
                    available = checked(Int64.Parse(fields[3]) * 1024);
                }
            }
            Check(available >= required, "فضای خالی دیسک کافی نیست. حداقل فضای لازم " +
                 ((required + 1073741823) / 1073741824) + " گیگابایت است.");
        }
    }

    // Only the managed App directory moves. User settings, licensing
    // history, older versions and Documents never belong to this transaction.
    internal sealed class Store {
        public readonly string Home, App, Backups;
        readonly string Journal;
        public Store(string root) {
            Home = Path.GetFullPath(root);
            Product.LocalOnly(Home);
            App = Path.Combine(Home, "App");
            Backups = Path.Combine(Home, "Backups");
            Journal = Path.Combine(Home, ".transaction");
        }
        public FileStream Lock() {
            Directory.CreateDirectory(Home);
            Product.LocalOnly(Home);
            string file = Path.Combine(Home, ".lock");
            Product.LocalOnly(file);
            // DeleteOnClose normally removes the lock on exit. A sudden loss
            // of power can leave an empty lock beside a managed install.
            var mode = FileMode.CreateNew;
            if (File.Exists(file) && new FileInfo(file).Length == 0 &&
                (File.Exists(Journal) || Owned(App))) mode = FileMode.Open;
            return new FileStream(file, mode, FileAccess.ReadWrite, FileShare.None,
                                  4096, FileOptions.DeleteOnClose);
        }
        public static bool Owned(string folder) {
            var file = Path.Combine(folder, Product.StampFile);
            return Directory.Exists(folder) && !Product.Reparse(folder) && File.Exists(file)
                && !Product.Reparse(file) && new FileInfo(file).Length <= 128 &&
                File.ReadAllText(file, Product.Utf8) == Product.Stamp;
        }
        public static void Mark(string folder) {
            Product.WriteNew(Path.Combine(folder, Product.StampFile), Product.Utf8.GetBytes(Product.Stamp));
        }
        static void Validate(string path) {
            Product.Check(Owned(path), "The existing folder is not a managed Fast Viewshed installation. No files replaced.");
            Product.NoLinks(path);
        }
        public string NewStage() {
            string stage = Path.Combine(Home, ".new-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(stage);
            return stage;
        }
        public string BackupPath(string prefix) {
            Product.LocalOnly(Backups);
            Directory.CreateDirectory(Backups);
            return Path.Combine(Backups, prefix + Product.Token());
        }
        public void Recover() {
            if (!File.Exists(Journal)) return;
            Product.LocalOnly(Journal);
            string key = Product.Utf8.GetString(Product.ReadSmall(Journal, 128));
            Product.Check(key == "new" || Regex.IsMatch(key, @"^FVSStudio-\d{17}-[a-f0-9]{5}$"),
                          "Invalid recovery journal. Keep the backup folder intact.");
            string old = Path.Combine(Backups, key);
            Product.LocalOnly(old);
            // Power loss before the move leaves the prior installation intact.
            if (key == "new" || Directory.Exists(old)) {
                if (key != "new") Validate(old);
                if (Directory.Exists(App)) {
                    Validate(App);
                    Product.MoveFolder(App, BackupPath("Failed-"));
                }
                if (key != "new") Product.MoveFolder(old, App);
            } else {
                Validate(App);
            }
            File.Delete(Journal);
        }
        public string Apply(string replacement, Action<string> initialize, Action<string> register) {
            Validate(replacement);
            bool existing = Directory.Exists(App);
            if (existing) Validate(App);
            Product.Check(!File.Exists(Journal), "An earlier transaction is not resolved.");
            string backup = existing ? BackupPath(Product.Prefix) : null;
            Product.WriteNew(Journal, Product.Utf8.GetBytes(existing ? Path.GetFileName(backup) : "new"));
            try {
                if (existing) Product.MoveFolder(App, backup);
                Product.MoveFolder(replacement, App);
                initialize(App);
                register(App);
                File.Delete(Journal);
                return backup;
            } catch {
                Recover();
                throw;
            }
        }
        public string FindLatest() {
            Product.LocalOnly(Backups);
            var versions = Directory.Exists(Backups)
                ? Directory.GetDirectories(Backups, Product.Prefix + "*") : new string[0];
            Array.Sort(versions, StringComparer.Ordinal);
            for (int i = versions.Length - 1; i >= 0; --i) {
                if (Owned(versions[i])) return versions[i];
            }
            return null;
        }
        public string Latest() {
            var backup=FindLatest();
            if(backup!=null)return backup;
            throw new InvalidOperationException("نسخهٔ پشتیبان معتبر پیدا نشد.");
        }
    }
}
