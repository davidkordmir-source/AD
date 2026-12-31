using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace Studio {
    internal static class Inventory {
        const string FileName = ".fvs-files";
        // Capture the exact installed bytes after conda-unpack. Files added
        // or changed later remain in Backups on uninstall.
        public static void Record(string folder) {
            Product.NoLinks(folder);
            var results = new StringBuilder();
            foreach (var file in Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories)) {
                var rel = file.Substring(folder.Length + 1).Replace('\\','/');
                if (rel == FileName || rel == Product.StampFile) continue;
                Product.Relative(rel);
                results.Append(Product.Hash(file)).Append('\t').Append(rel).Append('\n');
            }
            Product.WriteNew(Path.Combine(folder, FileName), Product.Utf8.GetBytes(results.ToString()));
        }
        public static Dictionary<string,string> Read(string folder) {
            var known = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
            var inventory = Path.Combine(folder, FileName);
            Product.Check(File.Exists(inventory) && new FileInfo(inventory).Length < 16000000,
                          "Installation inventory not found. The folder was kept intact.");
            foreach (string line in File.ReadLines(inventory, Product.Utf8)) {
                var fields = line.Split('\t');
                Product.Check(fields.Length == 2 && Regex.IsMatch(fields[0], "^[a-f0-9]{64}$"),
                              "Invalid installation inventory. No files removed.");
                var name = Product.Relative(fields[1]);
                Product.Check(name != Product.StampFile && name != FileName, "Invalid inventory entry.");
                known.Add(name, fields[0]);
            }
            Product.Check(known.ContainsKey("FastViewshed.exe") && known.ContainsKey("runtime_win64.zip")
                          && known.ContainsKey("licensing.py"), "Incomplete installation inventory.");
            return known;
        }
        public static void VerifyProgram(string folder) {
            Product.Check(Store.Owned(folder), "Unrecognized backup.");
            Product.NoLinks(folder);
            var known = Read(folder);
            foreach (var item in known) {
                if (item.Key == "OFFLINE_INSTALL.log" || item.Key == "RUNTIME_READY.json" ||
                    item.Key.EndsWith(".pyc", StringComparison.OrdinalIgnoreCase)) continue;
                string file = Path.Combine(folder, item.Key);
                Product.Check(File.Exists(file) && Product.Hash(file) == item.Value,
                              "A backup file is damaged. Nothing restored: " + item.Key);
            }
            Product.Check(known["runtime_win64.zip"] == Product.RuntimeHash, "Wrong runtime.");
        }
        public static string Uninstall(Store store, Action<string> unregister, Action<string> reregister) {
            Product.Check(Store.Owned(store.App), "No managed Fast Viewshed installation was found.");
            Product.NoLinks(store.App);
            var known = Read(store.App);
            var hold = store.BackupPath("Removed-");
            Product.MoveFolder(store.App, hold);
            try { unregister(store.App); }
            catch {
                Product.MoveFolder(hold, store.App);
                reregister(store.App);
                throw;
            }
            // From here the program has been unregistered. On a locked file
            // the rest of the folder is retained instead of forcing deletion.
            foreach (var item in known) {
                var file = Path.Combine(hold, item.Key);
                if (!File.Exists(file)) continue;
                try {
                    var flags = File.GetAttributes(file);
                    if ((flags & (FileAttributes.ReparsePoint | FileAttributes.ReadOnly)) == 0
                            && Product.Hash(file) == item.Value) File.Delete(file);
                } catch (IOException) { /* locked or changed: retain the file */ }
                  catch (UnauthorizedAccessException) { /* respect local protections */ }
            }
            File.Delete(Path.Combine(hold, FileName));
            File.Delete(Path.Combine(hold, Product.StampFile));
            foreach (string dir in Directory.GetDirectories(hold, "*", SearchOption.AllDirectories)
                                       .OrderByDescending(d => d.Length))
                if (!Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir);
            if (Directory.EnumerateFileSystemEntries(hold).Any()) return hold;
            Directory.Delete(hold);
            return null;
        }
    }
}
