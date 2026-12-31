// In-process UI driver. Uses the shipping Build.exe and an entirely synthetic
// directory on a disposable Windows machine. No changes to production controls.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

internal static class OwnerTests {
    const BindingFlags Instance=BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Instance;
    const BindingFlags Static=BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Static;
    static void Check(bool ok,string label) { if(!ok)throw new InvalidDataException(label); }
    static object Run(Form window,string method,params object[] args) {
        return window.GetType().GetMethod(method,Instance).Invoke(window,args);
    }
    static T Field<T>(Form window,string field) {
        return (T)window.GetType().GetField(field,Instance).GetValue(window);
    }
    static void Capture(Form window,string path) {
        window.Refresh();Application.DoEvents();
        foreach(Control c in window.Controls) {
            if(!c.Visible)continue;
            Check(window.ClientRectangle.Contains(c.Bounds),"Control outside window: "+c.GetType().Name);
            if(c is Button)Check(TextRenderer.MeasureText(c.Text,c.Font).Width+4<c.Width,"Clipped button");
        }
        using(var image=new Bitmap(window.Width,window.Height)) {
            window.DrawToBitmap(image,new Rectangle(0,0,image.Width,image.Height));
            image.Save(path,ImageFormat.Png);
        }
    }
    [STAThread] static int Main(string[] args) {
        Check(Environment.Is64BitProcess && args.Length==4,"x64 fixture arguments required");
        string file=Path.GetFullPath(args[0]);
        string key=Path.GetFullPath(args[1]);
        string picture=Path.GetFullPath(args[2]);
        string views=Path.GetFullPath(args[3]);
        var assembly=Assembly.LoadFile(file);
        var type=assembly.GetType("Studio.OwnerWindow",true);
        type.GetMethod("EnableDpi",Static).Invoke(null,null);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        assembly.GetType("Studio.Offline",true).GetMethod("VerifySource",Static).Invoke(null,null);
        string output=Path.Combine(Path.GetDirectoryName(file),"Output");
        Check(!Directory.Exists(output),"Requires a fresh extraction");
        using(var form=(Form)Activator.CreateInstance(type,true)) {
            form.ShowInTaskbar=false;form.StartPosition=FormStartPosition.Manual;
            form.Location=new Point(-20000,-20000);form.Show();Application.DoEvents();
            var build=Field<Button>(form,"start");
            Check(!build.Enabled && build==form.AcceptButton,"No empty build");
            Run(form,"SelectPublic",key);
            Check(!build.Enabled,"Logo required for public key input");
            Run(form,"SelectImage",picture);
            Check(build.Enabled,"Valid test image and verifier should enable Build");
            foreach(int dpi in new[]{96,120,144,192}) {
                Run(form,"Fit",(float)dpi,new Rectangle(0,0,4000,2650));
                Capture(form,Path.Combine(views,"Owner-"+dpi+".png"));
            }
            Run(form,"Fit",192f,new Rectangle(0,0,1024,720));
            Capture(form,Path.Combine(views,"Owner-small.png"));
            if(Environment.GetEnvironmentVariable("HOSTED")=="github-hosted" &&
                    Environment.GetEnvironmentVariable("GITHUB_ACTIONS")=="true") {
                Field<Button>(form,"language").PerformClick();
                Check(build.Enabled && build.RightToLeft==RightToLeft.No && build.Text=="Build installer","English owner controls");
                foreach(int dpi in new[]{96,120,144,192}) {
                    Run(form,"Fit",(float)dpi,new Rectangle(0,0,4000,2650));
                    Capture(form,Path.Combine(views,"Owner-en-"+dpi+".png"));
                }
                Run(form,"Fit",192f,new Rectangle(0,0,1024,720));
                Capture(form,Path.Combine(views,"Owner-en-small.png"));
                Field<Button>(form,"language").PerformClick();
                Check(build.Enabled && build.RightToLeft==RightToLeft.Yes,"Restore original layout");
                Console.WriteLine("PASS bilingual build entry, four scales, small desktop and public selections retained");
            }
            using(var full=(Bitmap)Run(form,"Render",820,456)) {
                Check(full.GetPixel(410,149).B>130,"No test image in startup preview");
                full.Save(Path.Combine(views,"Preview.png"), ImageFormat.Png);
            }
            Console.WriteLine("PASS owner UI, 4 scales, small desktop, selection, previews, button states");
            build.PerformClick();
            Check(Field<bool>(form,"busy") && !build.Enabled,"Build must lock duplicate clicks");
            var watch=Stopwatch.StartNew();int ticks=0,progress=0;
            while(Field<bool>(form,"busy") && watch.Elapsed.TotalMinutes<15) {
                Application.DoEvents();Thread.Sleep(30);++ticks;
                int next=Field<ProgressBar>(form,"progress").Value;
                if(next>0)Check(next>=progress,"Progress went backwards");
                progress=next;
            }
            Check(ticks>10 && !Field<bool>(form,"busy") && progress==100,"Build did not reach a verified result");
            var result=Field<string>(form,"last");
            Check(result!=null && Directory.Exists(result) && Directory.GetFiles(result).Length==2 &&
                  Directory.GetDirectories(output).Length==1 && File.Exists(Path.Combine(result,"FastViewshed-Setup.exe")) &&
                  File.Exists(Path.Combine(result,"FastViewshed-Setup.exe.sha256")) &&
                  Field<Button>(form,"open").Enabled,"Only one verified customer output is expected");
            Check(Directory.GetDirectories(Path.GetDirectoryName(file),".session-*").Length==0,"Build left workspace");
            Capture(form,Path.Combine(views,"Owner-result.png"));
            var setup=Assembly.LoadFile(Path.Combine(result,"FastViewshed-Setup.exe"));
            var legacy=Path.Combine(views,"FastViewshed.exe");
            using(var source=setup.GetManifestResourceStream("Launcher"))
            using(var target=new FileStream(legacy,FileMode.CreateNew,FileAccess.Write))source.CopyTo(target);
            using(var repeat=(Form)Activator.CreateInstance(type,true)) {
                Run(repeat,"SelectPublic",legacy);
                Check(Convert.ToBase64String(Field<byte[]>(repeat,"verifier"))==
                      Convert.ToBase64String(Field<byte[]>(form,"verifier")),"Round-trip public resource differs");
                var original=Field<byte[]>(repeat,"original");
                Check(original!=null && Field<Button>(repeat,"use").Enabled && Field<Button>(repeat,"start").Enabled,
                      "Original artwork not available");
                Run(repeat,"SelectImage",Path.Combine(Path.GetDirectoryName(picture),"wide.png"));
                Check(Field<byte[]>(repeat,"logo")!=original,"Alternate PNG did not replace the opening");
                repeat.ShowInTaskbar=false;repeat.StartPosition=FormStartPosition.Manual;
                repeat.Location=new Point(-20000,-20000);repeat.Show();Application.DoEvents();
                Field<Button>(repeat,"use").PerformClick();
                Check(Field<byte[]>(repeat,"logo")==original,"Original image not restored");
                repeat.Close();
            }
            Console.WriteLine("PASS public-only FastViewshed.exe input, original startup image, change and restore PNG");
            form.Close();
            Console.WriteLine("PASS real Build button, responsive event loop, verified output only, workspace cleanup");
        }
        return 0;
    }
}
