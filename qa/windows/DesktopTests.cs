// Isolated Windows packaging exercise. No production registry or known-folder writes.
// Only run on trusted locally built setup files whose SHA-256 values you have checked.
using System;
using System.IO;
using System.Reflection;
using System.Collections.Generic;
using System.Windows.Forms;

namespace Studio {
    internal static class DesktopTests {
        static int checks;
        static Dictionary<string,object> record;
        static void Save(Dictionary<string,object> r) { record=r; }
        static void Expect(bool ok,string title) {
            Product.Check(ok,"Failed: "+title);
            ++checks;Console.WriteLine("PASS "+title);
        }
        static bool Refused(Action action) {
            try { action();return false; } catch {return true;}
        }
        static Assembly Source(string path,string digest) {
            path=Path.GetFullPath(path);Product.LocalOnly(path);
            Product.Check(Product.Hash(path)==digest,"Expected locally verified setup");
            return Assembly.LoadFile(path);
        }
        static void ReplaceLauncher(string app, Assembly source) {
            string file=Path.Combine(app,"FastViewshed.exe");
            using(var data=source.GetManifestResourceStream("Launcher"))
            using(var dst=File.Open(file,FileMode.Create,FileAccess.Write)) data.CopyTo(dst);
            File.Delete(Path.Combine(app,".fvs-files"));
            Inventory.Record(app);
        }
        static bool Binding(string local,string exe,string app) {
            var asm=Assembly.Load(File.ReadAllBytes(exe));
            var resolve=asm.GetType("FastViewshedLauncher",true).GetMethod("ResolveInstallation",
                BindingFlags.NonPublic|BindingFlags.Static);
            return String.Equals((string)resolve.Invoke(null,new object[]{local,exe}),app,StringComparison.OrdinalIgnoreCase);
        }
        static bool CustomBinding(string exe,string app) {
            var asm=Assembly.Load(File.ReadAllBytes(exe));
            var method=asm.GetType("FastViewshedLauncher",true).GetMethod("ResolveAt",
                BindingFlags.NonPublic|BindingFlags.Static);
            return String.Equals((string)method.Invoke(null,new object[]{app,exe}),app,StringComparison.OrdinalIgnoreCase);
        }
        static void VerifyPe(string path) {
            byte[] bytes=File.ReadAllBytes(path);
            int at=BitConverter.ToInt32(bytes,60);
            Expect(bytes[0]==77 && bytes[1]==90 && BitConverter.ToUInt32(bytes,at)==0x4550
                && BitConverter.ToUInt16(bytes,at+4)==0x8664 && BitConverter.ToUInt16(bytes,at+24)==523
                && BitConverter.ToUInt16(bytes,at+24+68)==2,"desktop file is an AMD64 Windows GUI executable");
        }
        [STAThread] public static int Main(string[] args) {
            Product.RequireHost();
            Product.Check(args.Length==3 || args.Length==5,"Expected scratch parent, trusted setup and digest, optional second setup and digest");
            string scratch=Path.GetFullPath(args[0]);Product.LocalOnly(scratch);
            Product.Check(Directory.Exists(scratch),"Choose a fresh local scratch parent");
            string home=Path.Combine(scratch,"shell-"+Guid.NewGuid().ToString("N").Substring(0,12));
            Product.Check(!Directory.Exists(home) && home.Length<102,"Choose an unused short temporary path");
            string local=Path.Combine(home,"Local");
            string standard=Path.Combine(local,"Programs","FVSStudio");
            string app=Path.Combine(standard.Length<=54?standard:Path.Combine(local,"FVSStudio"),"App");
            string desktop=Path.Combine(home,"DesktopFixture");
            string menu=Path.Combine(home,"StartFixture");
            string primary=Path.Combine(desktop,Product.Name+".exe");
            string second=Path.Combine(desktop,Product.Name+" (App).exe");
            string foreignLink=Path.Combine(desktop,Product.Name+".lnk");
            string start=Path.Combine(menu,Product.Name+".lnk");
            string recovery=Path.Combine(menu,Product.Name+" - Restore.lnk");
            var installer=Source(args[1],args[2]);
            Directory.CreateDirectory(app);
            try {
                installer.GetType("Studio.Setup",true).GetMethod("Stage",BindingFlags.NonPublic|BindingFlags.Static)
                    .Invoke(null,new object[]{app});
                Inventory.Record(app);
                var exe=Path.Combine(app,"FastViewshed.exe");
                var before=Product.Hash(exe);
                var localized=Path.Combine(home,"پوشه تست");
                Directory.CreateDirectory(localized);
                var target=Path.Combine(localized,"FastViewshed.exe");
                var link=Path.Combine(localized,"نمونه.lnk");
                File.Copy(exe,target,false);
                ShellIdentity.CreateLink(link,target,"",localized,target);
                ShellIdentity.Assign(link);
                Expect(ShellIdentity.Matches(link,target,"",target) && !ShellIdentity.Matches(link,target,"",exe) &&
                       !ShellIdentity.Matches(link,exe,"") &&
                       !ShellIdentity.Matches(link,target,"--unrelated"),"Persian shell path, icon location and strict argument ownership");
                Expect(Refused(delegate {ShellIdentity.CreateLink(link,exe,"",app,exe);}) &&
                       ShellIdentity.Matches(link,target,""),"existing shell file is never replaced");
                var add=new Action(delegate {Platform.RegisterAt(app,menu,desktop,record,Save);});
                var remove=new Action(delegate {Platform.UnregisterAt(app,menu,desktop,record,Save);});
                add();
                Expect(File.Exists(start) && !File.Exists(recovery) && Directory.GetFiles(menu,"*.lnk").Length==1,"Only one Start application entry");
                Expect(record!=null && (string)record["DisplayName"]==Product.Name && (string)record["DisplayVersion"]=="3.7.5"
                    && (string)record["InstallLocation"]==app && (string)record["DisplayIcon"]==exe
                    && ((string)record["UninstallString"]).Contains("Manage.ps1") && ((string)record["QuietUninstallString"]).EndsWith(" -Quiet"),
                    "Installed apps metadata captured in memory");
                Expect(!File.Exists(foreignLink) && Directory.GetFiles(desktop,"*.lnk").Length==0,"no Desktop .lnk created");
                Expect(Directory.GetFiles(desktop).Length==1 && Product.Hash(primary)==before,"desktop contains only the branded launcher");
                VerifyPe(primary);
                Expect(ShellIdentity.Matches(start,exe,"",exe),"Start icon references the installed launcher");
                Expect(Binding(local,primary,app) && Binding(local,exe,app),"both real entry points resolve the verified installed application");
                Expect(Refused(delegate{Binding(Path.Combine(home,"absent"),primary,app);}),"a missing installation is refused");
                Expect(CustomBinding(primary,(string)record["InstallLocation"]),"registration path and verified desktop entry agree");
                Expect(Refused(delegate{CustomBinding(primary,desktop);}),"desktop itself cannot act as an installation");
                string otherLocation=Path.Combine(home,"Chosen","FVSStudio","App");
                Directory.CreateDirectory(Path.GetDirectoryName(otherLocation));
                Directory.Move(app,otherLocation);
                try {
                    Expect(CustomBinding(primary,otherLocation),"custom local directory uses the same installed launcher");
                    Expect(Refused(delegate{Binding(local,primary,app);}),"a stale default location is refused");
                } finally {Directory.Move(otherLocation,app);}
                File.WriteAllText(Path.Combine(desktop,"Run_Fast_Viewshed.bat"),"test sentinel only");
                Expect(Binding(local,primary,app),"neighboring desktop files do not control the installation path");
                File.WriteAllText(foreignLink,"preserve");
                add();
                Expect(File.ReadAllText(foreignLink)=="preserve" && Product.Hash(primary)==before,"repair preserves pre-existing Desktop .lnk");
                if(args.Length==5) {
                    var other=Source(args[3],args[4]);
                    ReplaceLauncher(app,other);
                    Expect(Refused(delegate {Binding(local,primary,app);}),"stale desktop launcher rejected after an identity change");
                    add();
                    Expect(Product.Hash(primary)!=before && Binding(local,primary,app) &&
                        ShellIdentity.Matches(start,exe,"",exe),"repair refreshes the managed executable and preserves its Start icon");
                    ReplaceLauncher(app,installer);add();
                    Expect(Product.Hash(primary)==before && Binding(local,primary,app) &&
                        ShellIdentity.Matches(start,exe,"",exe),"restore reinstates the original managed executable and icon");
                }
                File.WriteAllText(primary,"foreign content");
                Expect(Refused(add) && File.ReadAllText(primary)=="foreign content" && !File.Exists(second),
                       "unrelated file is preserved without a second desktop name");
                remove();
                Expect(record==null && !File.Exists(second) && File.ReadAllText(primary)=="foreign content"
                    && File.ReadAllText(foreignLink)=="preserve" && !File.Exists(start) && !File.Exists(recovery),
                    "unregister removes only owned entries");
                File.WriteAllText(second,"second foreign file");
                Expect(Refused(add) && File.ReadAllText(second)=="second foreign file" && File.ReadAllText(primary)=="foreign content",
                    "two unrelated files block installation without data loss");
                File.Delete(second);File.Delete(primary);
                Expect(Refused(delegate { Platform.RegisterAt(app,menu,desktop,null,delegate(Dictionary<string,object> v){
                    if(v!=null)throw new IOException("injected registration failure");}); })
                    && !File.Exists(primary) && !File.Exists(start) && !File.Exists(recovery),
                    "registration failure rolls back newly created files");
                add();remove();
                Expect(!File.Exists(primary) && File.ReadAllText(foreignLink)=="preserve","normal removal keeps unrelated shortcuts");
                Expect(Refused(delegate{Platform.RegisterAt(app,desktop,desktop,null,Save);}),
                    "Start cannot be redirected onto the desktop");
                Console.WriteLine("Isolated shell checks passed: "+checks);
                return 0;
            } finally { Product.CleanTemporary(home); }
        }
    }
}
