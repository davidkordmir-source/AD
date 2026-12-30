// File transactions only, no registry or desktop calls. Runs on Mono and Windows.
using System;
using System.IO;
using System.Linq;
using System.IO.Compression;
using System.Text;
using System.Collections.Generic;

namespace Studio {
    internal static class FileTests {
        static int passed;
        [System.Runtime.InteropServices.DllImport("kernel32.dll", CharSet=System.Runtime.InteropServices.CharSet.Unicode,
                                                SetLastError=true)]
        static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFile(
            string path, uint access, uint share, IntPtr security, uint creation, uint flags, IntPtr template);
        static void TestRelease(string root) {
            var folder=Path.Combine(root,"Customer");
            var dest=Path.Combine(root,"Result");
            Directory.CreateDirectory(folder);
            Directory.CreateDirectory(dest);
            File.WriteAllText(Path.Combine(folder,Product.SetupName),"probe");
            File.WriteAllText(Path.Combine(dest,"unrelated"),"keep");
            Assert(Throws(()=>Product.MoveFolder(folder,dest)) &&
                File.ReadAllText(Path.Combine(dest,"unrelated"))=="keep" &&
                File.ReadAllText(Path.Combine(folder,Product.SetupName))=="probe","do not overwrite adjacent folders");
            var result=Path.Combine(root,"Build-Number");
            if(Product.Windows) {
                // A real Windows handle denying FILE_SHARE_DELETE until it is closed.
                using(var h=CreateFile(folder,0x80,3,IntPtr.Zero,3,0x02000000,IntPtr.Zero)) {
                    Assert(!h.IsInvalid,"hold temporary directory");
                    int blocked=0;
                    try { Directory.Move(folder,result); }
                    catch(IOException ex) { blocked=ex.HResult & 0xffff; }
                    catch(UnauthorizedAccessException ex) { blocked=ex.HResult & 0xffff; }
                    Assert(blocked==5 || blocked==32 || blocked==33,"Windows denies the first rename");
                    var unlock=new System.Threading.Thread(delegate() { System.Threading.Thread.Sleep(460);h.Close(); });
                    unlock.Start();
                    try { Product.MoveFolder(folder,result); } finally { unlock.Join(); }
                }
            } else Product.MoveFolder(folder,result);
            Assert(!Directory.Exists(folder) && File.ReadAllText(Path.Combine(result,Product.SetupName))=="probe",
                   "atomic publication survives temporary file locks");
        }
        static void Assert(bool condition,string test) {
            if (!condition) throw new Exception("FAILED: "+test);
            Console.WriteLine("PASS  "+test); ++passed;
        }
        static bool Throws(Action op) {
            try { op(); return false; } catch { return true; }
        }
        static string Stage(Store store,string flavor) {
            string path=store.NewStage();
            foreach (var name in new[]{"FastViewshed.exe","runtime_win64.zip","licensing.py"})
                File.WriteAllText(Path.Combine(path,name), flavor);
            Store.Mark(path);
            Inventory.Record(path);
            return path;
        }
        static string ReadApp(string path) { return File.ReadAllText(Path.Combine(path,"FastViewshed.exe")); }
        static void AttemptArchive(string path,params string[] files) {
            using (var buffer=new MemoryStream()) {
                using (var archive=new ZipArchive(buffer,ZipArchiveMode.Create,true)) {
                    foreach (string file in files) {
                        var e=archive.CreateEntry(file);
                        using(var dst=e.Open()) dst.WriteByte(1);
                    }
                }
                buffer.Position=0; Product.Unpack(buffer,path);
            }
        }
        static void Run(string root, string source) {
            TestRelease(root);
            var input=Path.Combine(root,"Build-Number",Product.SetupName);
            var verified=Product.Hash(input);
            var destination=Path.Combine(root,"Build-Reserved");
            string delivered=Path.Combine(destination,Product.SetupName);
            var damaged=Directory.CreateDirectory(Path.Combine(root,"damaged-session")).FullName;
            Assert(Throws(()=>Product.DeliverSetup(input,new string('0',64),damaged,destination)) &&
                   !Directory.Exists(destination),"no output on bad copy");
            var scratch=Directory.CreateDirectory(Path.Combine(root,"deliver-session")).FullName;
            using(var reader=new FileStream(input,FileMode.Open,FileAccess.Read,FileShare.Read)) {
                Product.DeliverSetup(input,verified,scratch,destination);
                Assert(Product.Hash(delivered)==verified && Product.Hash(input)==verified &&
                       File.ReadAllText(delivered+".sha256").Trim()==verified+"  "+Product.SetupName &&
                       Directory.GetFileSystemEntries(destination).Length==2,"verified customer copy with source still in use");
            }
            Assert(Throws(()=>Product.DeliverSetup(input,verified,scratch,destination)) &&
                   Product.Hash(delivered)==verified,"never replace delivered Setup");
            foreach (string unsafePath in new[]{"../bad","/tmp/bad","C:/bad","abc\\other","file:zone",
                     "file. ","con.txt","ok/../bad","a//b","dir./b","a/NUL","a\tb","x/COM1.log"}) {
                Assert(Throws(()=>Product.Relative(unsafePath)), "reject invalid path "+unsafePath.Replace('\t',' '));
            }
            var invalid=Path.Combine(root,"extract");
            Directory.CreateDirectory(invalid);
            Assert(Throws(()=>AttemptArchive(invalid,"../escaped")) && !File.Exists(Path.Combine(root,"escaped")),
                   "no archive traversal");
            Assert(Throws(()=>AttemptArchive(invalid,"abc.txt","ABC.txt")), "case aliases rejected");
            var directory=Path.Combine(root,"برنامه آزمایشی","FVSStudio");
            var store=new Store(directory);
            using (store.Lock()) {
                string earlier=Path.Combine(Path.GetDirectoryName(directory),"FastViewshed");
                Directory.CreateDirectory(earlier);
                File.WriteAllText(Path.Combine(earlier,"kept.dat"),"unchanged");
                Assert(Throws(()=>{ using(store.Lock()){} }), "concurrent installation blocked");
                Assert(Platform.SnapshotAt(store, earlier)==null, "skip unknown older installation");
                if (!String.IsNullOrEmpty(source)) {
                    foreach (string item in new[]{"FastViewshed_GUI.py","professional_ui.py"}) {
                        string text=File.ReadAllText(Path.Combine(source, item), Product.Utf8).Replace("\r\n","\n");
                        File.WriteAllText(Path.Combine(earlier,item),text.Replace("\n","\r\n"),new UTF8Encoding(true));
                    }
                    var before=Platform.SnapshotAt(store,earlier);
                    Assert(before!=null && File.Exists(Path.Combine(before,"SHA256.txt")) &&
                        Directory.GetFiles(before).Length==3, "backup only the verified original UI files and checksums");
                    Assert(Product.Hash(Path.Combine(earlier,"FastViewshed_GUI.py"))==Product.Hash(Path.Combine(before,"FastViewshed_GUI.py"))
                        && Product.Hash(Path.Combine(earlier,"professional_ui.py"))==Product.Hash(Path.Combine(before,"professional_ui.py")),
                        "preserve exact source bytes including CRLF and BOM");
                    File.AppendAllText(Path.Combine(earlier,"professional_ui.py"),"changed");
                    Assert(Platform.SnapshotAt(store,earlier)==null,"reject mixed 3.6.15 files");
                }
                string stage=Stage(store,"v1");
                Assert(Throws(()=>store.Apply(stage,x=>{throw new IOException("test");}, x=>{})) &&
                    !Directory.Exists(store.App),"first install failure does not expose a broken app");
                Assert(store.Apply(Stage(store,"v1"),x=>{},x=>{})==null && ReadApp(store.App)=="v1",
                       "clean installation with no predecessor");
                string newest=store.Apply(Stage(store,"v2"),x=>{},x=>{});
                Assert(ReadApp(newest)=="v1" && ReadApp(store.App)=="v2","reinstall keeps byte-exact previous version");
                Assert(Throws(()=>store.Apply(Stage(store,"bad-runtime"),x=>{throw new IOException("runtime");},x=>{}))
                       && ReadApp(store.App)=="v2", "automatic rollback if native initialization fails");
                Assert(Throws(()=>store.Apply(Stage(store,"bad-links"),x=>{},x=>{throw new IOException("shortcut");}))
                       && ReadApp(store.App)=="v2","automatic rollback if registration fails");
                Assert(!File.Exists(Path.Combine(directory,".transaction")),"journal cleared after rollback");
                var swap=store.Apply(store.Latest(),x=>{},x=>{});
                Assert(ReadApp(store.App)=="v1" && ReadApp(swap)=="v2","manual restore keeps displaced copy");
                var first=store.BackupPath(Product.Prefix);
                string journal=Path.Combine(directory,".transaction");
                File.WriteAllText(journal, Path.GetFileName(first));
                store.Recover();
                Assert(ReadApp(store.App)=="v1","recover interruption before backup move");
                File.WriteAllText(journal,Path.GetFileName(first));
                Directory.Move(store.App,first);
                store.Recover();
                Assert(ReadApp(store.App)=="v1","recover interruption after moving backup");
                File.WriteAllText(journal,Path.GetFileName(first));
                Directory.Move(store.App,first);
                Directory.Move(Stage(store,"pending"),store.App);
                store.Recover();
                Assert(ReadApp(store.App)=="v1","recover interruption during initialization");
                File.WriteAllText(journal,"../other");
                Assert(Throws(()=>store.Recover()) && ReadApp(store.App)=="v1", "reject manipulated recovery journal");
                File.Delete(journal);
                Assert(Throws(()=>Inventory.Uninstall(store,x=>{throw new IOException("test");},x=>{})) &&
                    ReadApp(store.App)=="v1","failed deregistration restores previous files");
                File.WriteAllText(Path.Combine(store.App,"user.txt"),"saved");
                File.WriteAllText(Path.Combine(store.App,"licensing.py"),"local change");
                var protectedFile=Path.Combine(store.App,"runtime_win64.zip");
                File.SetAttributes(protectedFile, File.GetAttributes(protectedFile) | FileAttributes.ReadOnly);
                string keep=Inventory.Uninstall(store,x=>{},x=>{});
                protectedFile=Path.Combine(keep,"runtime_win64.zip");
                Assert(File.Exists(protectedFile), "read-only files retained for review");
                File.SetAttributes(protectedFile, FileAttributes.Normal);
                Assert(!Directory.Exists(store.App) && File.ReadAllText(Path.Combine(keep,"user.txt"))=="saved"
                       && File.ReadAllText(Path.Combine(keep,"licensing.py"))=="local change" &&
                       !File.Exists(Path.Combine(keep,"FastViewshed.exe")),"uninstall preserves extra and changed files");
                Assert(File.ReadAllText(Path.Combine(earlier,"kept.dat"))=="unchanged","unrecognized earlier install is untouched");
                Directory.CreateDirectory(store.App);
                File.WriteAllText(Path.Combine(store.App,"foreign.txt"),"keep");
                Assert(Throws(()=>store.Apply(Stage(store,"new"),x=>{},x=>{})) &&
                    File.Exists(Path.Combine(store.App,"foreign.txt")), "foreign non-empty destination not overwritten");
                Assert(Throws(()=>Inventory.Uninstall(store,x=>{},x=>{})) &&
                    File.Exists(Path.Combine(store.App,"foreign.txt")),"foreign directory never uninstalled");
            }
            var interrupted=new Store(Path.Combine(root,"other-install"));
            Directory.CreateDirectory(interrupted.Home);
            Directory.Move(Stage(interrupted,"previous"),interrupted.App);
            string lockfile=Path.Combine(interrupted.Home,".lock");
            File.WriteAllBytes(lockfile,new byte[0]);
            using(interrupted.Lock()) {
                Assert(ReadApp(interrupted.App)=="previous","reopen stale empty lock in a managed folder");
                Assert(Throws(()=>{ using(interrupted.Lock()){} }), "active managed installation remains exclusive");
            }
            File.WriteAllText(lockfile,"not ours");
            Assert(Throws(()=>{ using(interrupted.Lock()){} }) && File.ReadAllText(lockfile)=="not ours",
                   "a nonempty foreign lock file is never deleted");
            if (!Product.Windows) {
                var sym=Path.Combine(root,"linked");
                var info=new System.Diagnostics.ProcessStartInfo("/bin/ln","-s "+Product.Quote(invalid)+" "+Product.Quote(sym)){
                    UseShellExecute=false};
                using(var p=System.Diagnostics.Process.Start(info)) { p.WaitForExit(); Assert(p.ExitCode==0,"created disposable test link"); }
                Assert(Throws(()=>Product.NoLinks(sym)) && Throws(()=>new Store(sym)),"reject linked destinations");
                File.Delete(sym);
            }
            Console.WriteLine("File tests passed: "+passed);
        }
        public static int Main(string[] args) {
            string temp=Path.Combine(Path.GetTempPath(),"FVSStudio-FileTests-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(temp);
            try { Run(temp,args.Length==1 ? args[0] : null); return 0; }
            finally { Product.CleanTemporary(temp); }
        }
    }
}
