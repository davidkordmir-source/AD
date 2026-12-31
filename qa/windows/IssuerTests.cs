// Run only via Test-Issuer.ps1 on empty, disposable GitHub-hosted Windows.
// The entry assembly is the exact one we distribute. All identities here are ephemeral.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;
using Timer=System.Windows.Forms.Timer;

static class IssuerTests {
    const BindingFlags F=BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public;
    static string root,kit,home,art,phase;
    static Assembly entry;
    static void Assert(bool ok,string message) {if(!ok)throw new InvalidOperationException("QA-"+message);}
    static void Pass(string text) {Console.WriteLine("PASS "+text);}
    static object Call(object form,string method,params object[] args) {
        return form.GetType().GetMethod(method,F).Invoke(form,args);
    }
    static T Get<T>(object form,string name) {
        return (T)form.GetType().GetField(name,F).GetValue(form);
    }
    static Button Btn(Form f,string name){return Get<Button>(f,name);}
    static void Confirm(Form f,string action,bool consent) {
        bool seen=false;
        using(var watch=new Timer{Interval=90}) {
            watch.Tick+=delegate{
                var child=Application.OpenForms.Cast<Form>().FirstOrDefault(c=>c.GetType().Name=="IssuerConfirm");
                if(child==null)return;
                watch.Stop();
                try {
                    var ok=Btn(child,"approve");
                    Assert(!ok.Enabled && child.AcceptButton==Btn(child,"cancel"),"default-cancel");
                    if(consent) Get<CheckBox>(child,"agree").Checked=true;
                    Assert(ok.Enabled==consent,"consent");
                    seen=true;
                    (consent?ok:Btn(child,"cancel")).PerformClick();
                } finally {if(child.Visible && child.DialogResult==DialogResult.None)child.Close();}
            };
            watch.Start();Btn(f,action).PerformClick();watch.Stop();
        }
        Assert(seen,"confirmation-"+action);
    }
    static void WithIssuer(Form parent,Action<Form> body) {
        bool visited=false;Exception failure=null;
        using(var timer=new Timer{Interval=100}) {
            timer.Tick+=delegate {
                var view=Application.OpenForms.Cast<Form>().FirstOrDefault(c=>c.GetType().Name=="IssuerView");
                if(view==null)return;
                timer.Stop();
                try {visited=true;body(view);}
                catch(Exception e){failure=e;}
                finally{if(view.Visible)view.Close();}
            };
            timer.Start();Btn(parent,"help").PerformClick();timer.Stop();
        }
        if(failure!=null)throw failure;
        Assert(visited,"open-from-build");
    }
    static void Capture(Form f,int dpi) {
        Call(f,"Fit",(float)dpi,new Rectangle(0,0,4096,2800));
        f.Refresh();Application.DoEvents();
        foreach(Control c in f.Controls) {
            Assert(f.ClientRectangle.Contains(c.Bounds),"outside-client");
            if(c is Button)Assert(TextRenderer.MeasureText(c.Text,c.Font).Width<c.Width,"clipped-button");
        }
        using(var image=new Bitmap(f.Width,f.Height)) {
            f.DrawToBitmap(image,new Rectangle(0,0,image.Width,image.Height));
            image.Save(Path.Combine(art,"Issuer-"+(Btn(f,"close").Text=="Back"?"en-":"fa-")+dpi+".png"),ImageFormat.Png);
        }
    }
    static string PathAt(string name){return Path.Combine(root,name);}
    static string Id(string folder){return Path.Combine(folder,"public_key.json");}
    static void Prepare(Form parent) {
        Assert(!Directory.Exists(home) && !File.Exists(home),"fresh-profile");
        WithIssuer(parent,delegate(Form v) {
            phase="empty";
            Assert(!Btn(v,"issue").Enabled && !Btn(v,"send").Enabled && !Btn(v,"pick").Enabled,"locked");
            foreach(int dpi in new[]{120,144,192,96})Capture(v,dpi);
            Btn(v,"local").PerformClick();
            Assert(!Directory.Exists(home) && !Btn(v,"send").Enabled,"no-silent-key");
            phase="cancel-creation";
            Confirm(v,"create",false);
            Assert(!Directory.Exists(home),"cancelled-creation");
            phase="create";
            Confirm(v,"create",true);
            Assert(Btn(v,"send").Enabled && !Btn(v,"create").Enabled && File.Exists(Id(home)),"creation");
            Assert(File.Exists(Path.Combine(home,"Private_Key.dpapi")),"dpapi");
            Assert(Directory.GetFiles(home).Length==2,"no-other-files");
            phase="public-only";
            File.Copy(Id(home),Id(PathAt("New")));
            string only=PathAt("PublicOnly");Directory.CreateDirectory(only);
            File.Copy(Id(home),Id(only));
            Call(v,"OpenFolder",only);
            Assert(!Btn(v,"send").Enabled && !Btn(v,"issue").Enabled && Directory.GetFiles(only).Length==1,"public-only");
            Confirm(v,"create",true);
            Assert(!Btn(v,"send").Enabled && File.ReadAllBytes(Id(home)).SequenceEqual(File.ReadAllBytes(Id(only))),"no-rotate");
            Btn(v,"local").PerformClick();
            Assert(Btn(v,"send").Enabled,"reopen");
            Btn(v,"send").PerformClick();
        });
        Assert(Get<byte[]>(parent,"verifier").SequenceEqual(File.ReadAllBytes(Id(home))),"public-transfer");
        Pass("issuer entry, four UI scales, cancel, explicit creation, DPAPI CurrentUser, public-only refusal and no rotation");
        phase="bilingual";
        Btn(parent,"language").PerformClick();
        Assert(Btn(parent,"help").Text=="Identity and license issuer" && Btn(parent,"help").RightToLeft==RightToLeft.No,"english-owner");
        WithIssuer(parent,delegate(Form v) {
            Assert(Get<TextBox>(v,"customer").RightToLeft==RightToLeft.No && Btn(v,"send").Enabled,"english-issuer");
            foreach(int dpi in new[]{120,144,192,96})Capture(v,dpi);
        });
        Pass("English issuer, selected original identity retained, four scales");
        phase="build-click";
        Call(parent,"SelectImage",PathAt("demo.png"));
        var button=Btn(parent,"start");
        Assert(button.Enabled,"ready");
        button.PerformClick();
        var time=Stopwatch.StartNew();
        while(Get<bool>(parent,"busy") && time.Elapsed.TotalMinutes<12) {
            Application.DoEvents();System.Threading.Thread.Sleep(40);
        }
        string output=Get<string>(parent,"last");
        Assert(output!=null && Directory.GetFiles(output).Length==2 && File.Exists(Path.Combine(output,"FastViewshed-Setup.exe")),"approved-build");
        Pass("issuer public data transferred to real Build button, separate setup and checksum");
    }
    static void Bad(Form view,string input,string text) {
        File.WriteAllText(input,text,new UTF8Encoding(false));
        Call(view,"SelectRequest",input);
        Assert(!Btn(view,"issue").Enabled && !Get<TextBox>(view,"customer").Enabled,"invalid-request");
    }
    static void RunDocument(Form v,string name,string folder) {
        bool timed=name=="timed";
        string input=Path.Combine(folder,name+".fvrequest"),output=Path.Combine(folder,name+".fvlicense");
        string text=File.ReadAllText(input);
        string bad=Path.Combine(folder,"invalid.fvrequest");
        phase="negative-requests";
        Bad(v,bad,"{}");Bad(v,bad,text+"{}");Bad(v,bad,new String(' ',32769));
        Bad(v,bad,text.Replace("first_activation","other"));
        Bad(v,bad,text.Replace("mac_ids","bad_list"));
        Bad(v,bad,text.Replace("FastViewshed","Other"));
        Bad(v,bad,text.Insert(text.IndexOf('{')+1,"\"version\":2,"));
        Bad(v,bad,text.Replace("\"device_id\"","\"extra\":0,\"device_id\""));
        Bad(v,bad,text.Replace("\"version\": 2","\"version\": true"));
        Bad(v,bad,text.Replace("\"mac_ids\": [","\"mac_ids\": [\"bad\","));
        string unrelated=Path.Combine(PathAt(folder.EndsWith("New")?"Old":"New"),name+".fvrequest");
        Call(v,"SelectRequest",unrelated);
        Assert(!Get<TextBox>(v,"customer").Enabled,"other-issuer");
        phase="form-"+name;
        var inputName=Get<TextBox>(v,"customer");var save=Get<TextBox>(v,"destination");
        var value=Get<NumericUpDown>(v,"days");var always=Get<CheckBox>(v,"unlimited");
        Call(v,"SelectRequest",input);
        Assert(inputName.Enabled && !Btn(v,"issue").Enabled && value.Minimum==1 && value.Maximum==36500,"valid-request");
        inputName.Text=timed?"نمونه آفلاین":"Example Owner";
        value.Value=37;always.Checked=!timed;
        Assert(value.Enabled==timed,"term");
        save.Text=output;Confirm(v,"issue",false);
        Assert(!File.Exists(output),"cancelled-issue");
        string collision=Path.Combine(folder,"keep.fvlicense");
        if(!File.Exists(collision))File.WriteAllText(collision,"CANARY");
        save.Text=collision;Confirm(v,"issue",true);
        Assert(File.ReadAllText(collision)=="CANARY","no-overwrite");
        save.Text=Path.Combine(kit,"blocked.fvlicense");Confirm(v,"issue",true);
        Assert(!File.Exists(save.Text),"outside-kit");
        save.Text=output;
        File.WriteAllText(input,text+" ");
        Confirm(v,"issue",true);
        Assert(!File.Exists(output),"changed-request");
        File.WriteAllText(input,text,new UTF8Encoding(false));
        Call(v,"SelectRequest",input);
        inputName.Text=timed?"نمونه آفلاین":"Example Owner";
        value.Value=37;always.Checked=!timed;save.Text=output;
        phase="save-"+name;Confirm(v,"issue",true);
        Assert(File.Exists(output) && new FileInfo(output).Length<=32768,"signed-file");
        Assert(!Btn(v,"issue").Enabled && inputName.Text=="" && save.Text=="","clear-selection");
    }
    static void Exercise(Form parent) {
        Assert(Btn(parent,"start").Text=="Build installer","language-after-restart");
        foreach(string label in new[]{"Old","New"}) {
            if(label=="New"){
                Btn(parent,"language").PerformClick();
                Assert(Btn(parent,"start").RightToLeft==RightToLeft.Yes,"persian-owner");
            }
            phase="unlock-"+label;
            WithIssuer(parent,delegate(Form v) {
                if(label=="Old") {
                    Call(v,"OpenFolder",PathAt("Invalid"));
                    Assert(!Btn(v,"pick").Enabled,"invalid-key");
                    Call(v,"OpenFolder",PathAt("OtherIdentity"));
                    Assert(!Btn(v,"pick").Enabled,"mismatched-key");
                    Call(v,"OpenFolder",PathAt("Legacy"));
                } else Btn(v,"local").PerformClick();
                Assert(Btn(v,"pick").Enabled && !Btn(v,"create").Enabled,"valid-vault");
                foreach(string name in new[]{"timed","unlimited"})RunDocument(v,name,PathAt(label));
            });
            Pass(label+" DPAPI issuer signed 37-day and Unlimited via GUI, malformed and foreign requests refused, cancel and output safety");
        }
    }
    [STAThread] static int Main(string[] args) {
        try {
            phase="environment";
            Assert(args.Length==3 && Environment.GetEnvironmentVariable("HOSTED")=="github-hosted" &&
                Environment.GetEnvironmentVariable("GITHUB_ACTIONS")=="true" &&
                Environment.GetEnvironmentVariable("RUNNER_OS")=="Windows" &&
                String.Equals(Environment.GetEnvironmentVariable("GITHUB_REPOSITORY"),"davidkordmir-source/AD",StringComparison.OrdinalIgnoreCase),"disposable");
            string work=Path.GetFullPath(Environment.GetEnvironmentVariable("GITHUB_WORKSPACE"))+"\\";
            root=Path.GetFullPath(args[1]);kit=Path.GetDirectoryName(Path.GetFullPath(args[0]));
            art=PathAt("Views");
            Assert(root.StartsWith(work,StringComparison.OrdinalIgnoreCase) && kit.StartsWith(work,StringComparison.OrdinalIgnoreCase),"isolation");
            entry=Assembly.LoadFile(Path.Combine(kit,"Build.exe"));
            var type=entry.GetType("Studio.OwnerWindow",true);
            home=(string)entry.GetType("Studio.IssuerVault",true).GetProperty("Home",BindingFlags.NonPublic|BindingFlags.Static).GetValue(null,null);
            type.GetMethod("EnableDpi",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,null);
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
            using(var parent=(Form)Activator.CreateInstance(type,true)) {
                parent.ShowInTaskbar=false;parent.StartPosition=FormStartPosition.Manual;
                parent.Location=new Point(-20000,-20000);parent.Show();Application.DoEvents();
                if(args[2]=="create")Prepare(parent);
                else {Assert(args[2]=="issue","phase");Exercise(parent);}
                parent.Close();
            }
            return 0;
        } catch(Exception exception) {
            Console.WriteLine("FAIL issuer QA "+phase+" "+exception.GetType().Name);
            if(exception.Message.StartsWith("QA-"))Console.WriteLine(exception.Message);
            return 1;
        }
    }
}
