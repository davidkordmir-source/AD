// Filesystem integration test only. Run only on a trusted installer that you built.
// It never executes the application, a Windows command, or license activation.
// Needs 6 GiB of temporary space. Windows runtime initialization and the shell
// are deliberately excluded here. Use Test-Windows.ps1 for the native checks.
using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Collections.Generic;

namespace Studio {
    internal static class FullPayload {
        static int largest;
        static void Extract(string app) {
            var runtime=Path.Combine(app,"runtime_offline");
            var archive=Path.Combine(app,"runtime_win64.zip");
            var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            long count=0,bytes=0;
            using (var stream=File.OpenRead(archive))
            using (var zip=new ZipArchive(stream,ZipArchiveMode.Read)) {
                foreach (var item in zip.Entries) {
                    var path=Product.Relative(item.FullName.TrimEnd('/'));
                    Product.Check(seen.Add(path),"Ambiguous archive path.");
                    var target=Path.Combine(runtime,path);
                    if (item.FullName.EndsWith("/")) Directory.CreateDirectory(target);
                    else {
                        Directory.CreateDirectory(Path.GetDirectoryName(target));
                        using (var input=item.Open())
                        using (var output=File.Open(target,FileMode.CreateNew,FileAccess.Write)) {
                            input.CopyTo(output);
                            Product.Check(output.Length==item.Length,"Truncated runtime.");
                            bytes+=output.Length;
                        }
                    }
                    count++;
                }
            }
            Product.Check(bytes==1715497927L && count==22844,"Unexpected runtime contents.");
            Inventory.Record(app);
            var contents=Inventory.Read(app);
            foreach (var rel in contents.Keys) {
                int prefix=0;
                foreach(var name in new[]{"Removed-","Failed-","U370-","U371-","Return-",Product.Prefix})
                    prefix=Math.Max(name.Length,prefix);
                int length=54+1+"Backups".Length+1+prefix+Product.Token().Length+1+rel.Length;
                largest=Math.Max(largest,length);
            }
            Product.Check(largest<260,"A Windows backup file path is too long.");
            Product.Check(contents.ContainsKey(Path.Combine("runtime_offline","python.exe")) &&
                          contents.ContainsKey("FastViewshed.exe"),"Missing launcher or runtime.");
            Console.WriteLine("PASS  extracted "+count+" runtime entries, "+bytes+" bytes, inventoried "+contents.Count+" program files");
        }
        public static int Main(string[] args) {
            Product.Check(args.Length==3,"Expected local setup, its trusted SHA256, and test parent directory.");
            var setup=Path.GetFullPath(args[0]);
            Product.LocalOnly(setup);
            Product.Check(Product.Hash(setup)==args[1],"Setup SHA256 mismatch.");
            var stage=Assembly.LoadFile(setup).GetType("Studio.Setup",true)
                         .GetMethod("Stage",BindingFlags.Static|BindingFlags.NonPublic);
            Product.Check(stage!=null,"Missing setup stage method.");
            string parent=Path.GetFullPath(args[2]);
            Product.LocalOnly(parent);
            Product.FreeSpace(parent,6L*1024*1024*1024);
            var id=Guid.NewGuid().ToString("N");
            var home=Path.Combine(parent,Product.Windows ? "ت "+id.Substring(0,12) : "آزمون نصب "+id);
            Product.Check(!Product.Windows || home.Length<=54,"Choose a shorter local temporary parent path.");
            Product.Check(!Directory.Exists(home),"Unexpected existing directory.");
            var store=new Store(home);
            try {
                using (store.Lock()) {
                    var first=store.NewStage();
                    stage.Invoke(null,new object[]{first});
                    var previous=store.Apply(first,Extract,delegate {});
                    Product.Check(previous==null,"First install unexpectedly depends on an earlier installation.");
                    string custom=Path.Combine(store.App,"user file.txt");
                    Product.WriteNew(custom,Product.Utf8.GetBytes("private sentinel"));
                    string program=Path.Combine(store.App,"FastViewshed.exe");
                    var before=Product.Hash(program);
                    var next=store.NewStage();
                    stage.Invoke(null,new object[]{next});
                    var prior=store.Apply(next,Extract,delegate {});
                    Product.Check(prior==store.Latest() && !File.Exists(custom),"Backup missing.");
                    Inventory.VerifyProgram(prior);
                    Console.WriteLine("PASS  two complete extractions and verification of the full backup");
                    string retained=store.Apply(prior,Inventory.VerifyProgram,delegate {});
                    Product.Check(Store.Owned(retained) && Product.Hash(program)==before &&
                        File.ReadAllText(custom)=="private sentinel","Restore did not preserve the original files.");
                    Console.WriteLine("PASS  restore with the displaced copy retained");
                    var removed=Inventory.Uninstall(store,delegate {},delegate {});
                    Product.Check(!File.Exists(program) && removed!=null &&
                        File.ReadAllText(Path.Combine(removed,"user file.txt"))=="private sentinel" &&
                        Directory.GetFiles(removed,"*",SearchOption.AllDirectories).Length==1,
                        "Uninstall did not retain only the extra test file.");
                    Console.WriteLine("PASS  removal preserved only the added sentinel file");
                    Console.WriteLine("Maximum calculated managed path length before native initialization: "+largest);
                    Console.WriteLine("Filesystem checks only. Native Windows installation and activation were not run.");
                }
            } finally { Product.CleanTemporary(home); }
            return 0;
        }
    }
}
