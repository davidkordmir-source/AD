// Build against the production form. No actual installer callback or shell writes.
using System;
using System.Diagnostics;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Threading;
using System.Collections.Generic;
using System.Windows.Forms;
namespace Studio {
    internal static class WizardTests {
        static int count;
        static void Expect(bool ok,string message) {
            if(!ok)throw new InvalidDataException(message);
            ++count;
        }
        static Button Action(Wizard w) {return (Button)w.AcceptButton;}
        static bool Refuses(Action f) {try {f();return false;}catch(IOException){return true;}catch(InvalidDataException){return true;}}
        static void Capture(Wizard w,string file) {
            w.Refresh();Application.DoEvents();
            foreach(Control c in w.Controls) {
                if(!c.Visible)continue;
                Expect(w.ClientRectangle.Contains(c.Bounds),"A control is clipped: "+c.Name);
                if(c is Button)Expect(TextRenderer.MeasureText(c.Text,c.Font).Width+6<c.Width,"Button text too long: "+c.Text);
            }
            using(var b=new Bitmap(w.Width,w.Height))
            using(var dst=new FileStream(file,FileMode.CreateNew)) {
                w.DrawToBitmap(b,new Rectangle(0,0,b.Width,b.Height));b.Save(dst,ImageFormat.Png);
            }
        }
        static void Until(Func<bool> done) {
            var sw=Stopwatch.StartNew();
            while(!done() && sw.ElapsedMilliseconds<8000) {Application.DoEvents();Thread.Sleep(12);}
            Expect(done(),"Wizard did not respond");
        }
        [STAThread] public static int Main(string[] args) {
            Product.RequireHost();
            Wizard.EnableDpi();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string home=Path.GetFullPath(args[0]);
            Product.LocalOnly(home);Directory.CreateDirectory(home);
            string start=Path.Combine(home,"Local");
            Directory.CreateDirectory(start);
            string proposed=Platform.Under(start);
            Expect(Path.GetFileName(proposed)=="FVSStudio","Versioned root");
            Expect(proposed==Platform.Under(start),"Stable path");
            Expect(Refuses(delegate{Platform.ValidateRoot(Path.Combine(start,"..","FVSStudio"));}),"Ambiguous path");
            Expect(Refuses(delegate{Platform.ValidateRoot(Path.Combine(start,new string('f',64),"FVSStudio"));}),"Long path");
            Expect(Refuses(delegate{Platform.ValidateRoot(Path.Combine(start,"FVS370"));}),"Previous version");
            var vals=new Dictionary<string,object>{{"DisplayName",Product.Name},{"DisplayVersion","3.7.3"},{"InstallLocation",Path.Combine(proposed,"App")}};
            Expect(Platform.RegisteredRoot(vals)==proposed,"Custom location persisted in a mock installation record");
            vals["DisplayVersion"]="3.7.0";
            Expect(Refuses(delegate{Platform.RegisteredRoot(vals);}),"Old registration");
            using(var w=new Wizard(@"C:\Maps\FVSStudio",false)) {
                w.Opacity=0;w.ShowInTaskbar=false;w.StartPosition=FormStartPosition.Manual;
                w.Location=new Point(-20000,-20000);w.Show();Application.DoEvents();
                foreach(int dpi in new[]{96,120,144,192}) {
                    w.Fit(dpi,new Rectangle(0,0,4000,2600));
                    w.Present(0,"");
                    Capture(w,Path.Combine(home,"Start-"+dpi+".png"));
                    w.Present(1,"بررسی فایل‌ها");
                    w.Report(43,"آماده‌سازی محیط آفلاین ممکن است چند دقیقه طول بکشد.");
                    Capture(w,Path.Combine(home,"Progress-"+dpi+".png"));
                    w.Present(3,"برای نصب، پوشه‌ای با دسترسی نوشتن انتخاب کنید.");
                    Capture(w,Path.Combine(home,"Error-"+dpi+".png"));
                    w.Present(2,"");
                    Capture(w,Path.Combine(home,"Finish-"+dpi+".png"));
                }
                w.Fit(192,new Rectangle(0,0,1366,728));
                Expect(w.Width<=1366&&w.Height<=728,"Small screen fit");
                // Exercise the actual submit, error, retry and finish button handlers.
                w.SelectParent(start);
                int calls=0;
                w.Present(0,"");
                w.InstallAction=delegate(string path,Action<int,string> callback) {
                    if(path!=proposed)throw new Exception("Path changed");
                    ++calls;callback(55,"نمونه");
                    if(calls==1)throw new IOException("آزمون خطا");
                    return null;
                };
                Action(w).PerformClick();Until(delegate{return w.Result==1;});
                Action(w).PerformClick();Expect(Action(w).Text=="شروع نصب","Return to path");
                Action(w).PerformClick();Until(delegate{return w.Result==0;});
                Expect(calls==2 && Action(w).Text=="پایان","Two actions, retry successful");
                Action(w).PerformClick();
            }
            Console.WriteLine("PASS wizard checks "+count+"; four views x four DPI settings; no user installation.");
            return 0;
        }
    }
}
