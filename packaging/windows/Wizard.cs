using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace Studio {
    internal sealed class Wizard : Form {
        [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr mode);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        public static void EnableDpi() {
            try { if(!SetProcessDpiAwarenessContext(new IntPtr(-4)))SetProcessDPIAware(); }
            catch(EntryPointNotFoundException) {SetProcessDPIAware();}
        }

        internal static readonly Color Ink=InstallDialog.Ink, Teal=InstallDialog.Accent,
            Muted=InstallDialog.Muted, Paper=InstallDialog.Panel, Canvas=InstallDialog.Canvas,
            Line=Color.FromArgb(71,88,104), Alert=InstallDialog.Alert;
        const int W=932,H=568, Rail=680;
        const TextFormatFlags Rtl=TextFormatFlags.RightToLeft|TextFormatFlags.Right|
            TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix;
        static readonly string[] stagesFa={"محل نصب","نصب برنامه","پایان"};
        static readonly string[] stagesEn={"Location","Installation","Finish"};
        static readonly string[] detailsFa={"انتخاب پوشه و بررسی فضا","آماده‌سازی و ثبت در ویندوز","بررسی نتیجه"};
        static readonly string[] detailsEn={"Folder and disk space","Files and registration","Review the result"};
        readonly SoftButton language=new SoftButton();
        bool english=DisplayLanguage.English;
        string lastNote="";
        Exception failure;
        string T(string fa,string en) {return english?en:fa;}
        RightToLeft Direction {get {return english?RightToLeft.No:RightToLeft.Yes;}}
        // Mirror geometry in logical units, never the icon, path, or product wordmark.
        int X(int x,int width=0){return english?W-x-width:x;}
        readonly bool fixedPath;
        bool upgrading,restoring;
        Func<string,Action<int,string>,string> restoreAction;
        readonly SoftButton restore=new SoftButton(),launch=new SoftButton();
        readonly System.Windows.Forms.Timer elapsed=new System.Windows.Forms.Timer();
        readonly System.Diagnostics.Stopwatch duration=new System.Diagnostics.Stopwatch();
        string step="";
        internal void ConfigureExisting(bool previous,Func<string,Action<int,string>,string> rollback) {
            upgrading=previous;restoreAction=rollback;
            Present(0,"");
        }
        void TimeLabel() {
            int seconds=(int)duration.Elapsed.TotalSeconds;
            status.Text=step+"    •    "+Number(seconds/60)+T(" دقیقه و "," min ")+Number(seconds%60)+T(" ثانیه"," sec");
            status.AccessibleName=status.Text;
        }
        void OpenStudio() {
            try {
                var home=Platform.ExistingRoot();
                Product.Check(home!=null && home==selected,"نشانی نصب تغییر کرده است.");
                var dir=Path.Combine(home,"App");
                var file=Path.Combine(dir,"FastViewshed.exe");
                Product.LocalOnly(file);
                Product.Check(Store.Owned(dir) && Inventory.Read(dir)["FastViewshed.exe"]==Product.Hash(file),
                    "کنترل فایل اجرایی ناموفق بود.");
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(file) {
                    WorkingDirectory=dir, UseShellExecute=false
                });
                Close();
            } catch(Exception) {
                InstallDialog.Notify(this,T("برنامه باز نشد. فایل نصب را برای ترمیم دوباره باز کنید.",
                    "Studio could not open. Run Setup again to repair it."),true);
            }
        }
        readonly Label heading=new Label(), intro=new Label(), status=new Label(), finalLocation=new Label(),
            pathTitle=new Label(), description=new Label(), secondNote=new Label(), percent=new Label();
        readonly TextBox path=new TextBox(), detailBox=new TextBox();
        readonly SoftButton browse=new SoftButton(), primary=new SoftButton(), secondary=new SoftButton();
        readonly ToolTip hints=new ToolTip();
        readonly Meter accessibleBar=new Meter();
        readonly Icon mark;
        [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
        static extern int SHDefExtractIconW(string file,int index,uint flags,out IntPtr large,IntPtr small,uint size);
        [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr value);
        static Icon LargeIcon() {
            IntPtr h;
            string file=typeof(Wizard).Assembly.Location;
            if(SHDefExtractIconW(file,0,0,out h,IntPtr.Zero,128)!=0||h==IntPtr.Zero)
                return Icon.ExtractAssociatedIcon(file);
            try {return (Icon)Icon.FromHandle(h).Clone();}finally{DestroyIcon(h);}
        }
        sealed class Meter : ProgressBar {
            internal Meter() {
                SetStyle(ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.AllPaintingInWmPaint,true);
            }
            protected override void OnPaint(PaintEventArgs e) {
                var g=e.Graphics;g.Clear(Canvas);g.SmoothingMode=SmoothingMode.AntiAlias;
                using(var track=Shape(new RectangleF(0,0,Width-1,Height-1),Height/2f))
                using(var brush=new SolidBrush(Line))g.FillPath(brush,track);
                int len=(int)Math.Round((Width-1)*(Value/100.0));
                if(len>0)using(var p=Shape(new RectangleF(RightToLeft==RightToLeft.Yes?Width-1-len:0,0,len,Height-1),Height/2f))
                using(var green=new SolidBrush(Teal))g.FillPath(green,p);
            }
        }
        float scale=1;
        int page, progress;
        bool busy;
        string selected;
        public Func<string,Action<int,string>,string> InstallAction;
        public int Result {get;private set;}

        static Font Face(float px,bool bold) {
            return new Font("Segoe UI",px,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
        }
        static GraphicsPath Shape(RectangleF rect,float radius) {
            var p=new GraphicsPath();float d=Math.Min(2*radius,Math.Min(rect.Width,rect.Height));
            p.AddArc(rect.Left,rect.Top,d,d,180,90);
            p.AddArc(rect.Right-d,rect.Top,d,d,270,90);
            p.AddArc(rect.Right-d,rect.Bottom-d,d,d,0,90);
            p.AddArc(rect.Left,rect.Bottom-d,d,d,90,90);
            p.CloseFigure();return p;
        }
        sealed class SoftButton : Button {
            public bool Filled;
            public Color Surround=Canvas;
            protected override void OnPaint(PaintEventArgs e) {
                var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
                g.Clear(Surround);
                bool hot=Enabled && ClientRectangle.Contains(PointToClient(Cursor.Position));
                Color fill=Filled?(hot?Color.FromArgb(6,100,92):InstallDialog.Primary):
                    (hot?Color.FromArgb(47,66,77):Paper);
                if(!Enabled)fill=Canvas;
                var b=new RectangleF(1,1,Width-3,Height-3);
                using(var p=Shape(b,Height*.20f))
                using(var bg=new SolidBrush(fill))
                using(var pen=new Pen(Filled?fill:Line,1.3f)) {
                    g.FillPath(bg,p);g.DrawPath(pen,p);
                }
                var fg=Enabled?(Filled?Color.White:Ink):Muted;
                TextRenderer.DrawText(g,Text,Font,ClientRectangle,fg,(RightToLeft==RightToLeft.Yes?TextFormatFlags.RightToLeft:TextFormatFlags.Left)|
                    TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix);
                if(Focused && ShowFocusCues) {
                    var rect=Rectangle.Inflate(ClientRectangle,-6,-6);
                    ControlPaint.DrawFocusRectangle(g,rect,fg,fill);
                }
            }
            protected override void OnMouseEnter(EventArgs e){base.OnMouseEnter(e);Invalidate();}
            protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);Invalidate();}
        }
        void LabelStyle(Label label, Color color) {
            label.RightToLeft=Direction;
            label.TextAlign=ContentAlignment.MiddleLeft;
            label.AutoEllipsis=false;label.UseMnemonic=false;
            label.ForeColor=color;label.BackColor=Color.Transparent;Controls.Add(label);
        }
        void ButtonStyle(SoftButton b,string caption,int tab,bool filled) {
            b.Text=caption;b.AccessibleName=caption;b.TabIndex=tab;b.Filled=filled;
            b.Cursor=Cursors.Hand;b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;
            b.RightToLeft=Direction;b.UseVisualStyleBackColor=false;
            Controls.Add(b);
        }
        public Wizard(string initial,bool existing) {
            FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
            StartPosition=FormStartPosition.CenterScreen;AutoScaleMode=AutoScaleMode.None;
            DoubleBuffered=true;BackColor=Canvas;KeyPreview=true;
            Icon=Icon.ExtractAssociatedIcon(typeof(Wizard).Assembly.Location);
            mark=LargeIcon();
            selected=initial;fixedPath=existing;Result=2;
            LabelStyle(heading,Ink);LabelStyle(intro,Muted);LabelStyle(status,Teal);
            LabelStyle(pathTitle,Ink);LabelStyle(description,Muted);LabelStyle(secondNote,Muted);LabelStyle(percent,Teal);
            percent.TextAlign=ContentAlignment.MiddleCenter;
            LabelStyle(finalLocation,Ink);finalLocation.Name="finalLocation";
            finalLocation.RightToLeft=RightToLeft.No;finalLocation.AutoEllipsis=true;
            path.ReadOnly=existing;path.Text=initial;path.MaxLength=1024;
            path.TextChanged+=delegate{if(page==0)PreviewPath();};
            path.BorderStyle=BorderStyle.None;path.BackColor=Paper;path.ForeColor=Ink;
            path.TabIndex=0;path.RightToLeft=RightToLeft.No;
            Controls.Add(path);
            detailBox.Multiline=true;detailBox.ReadOnly=true;detailBox.BorderStyle=BorderStyle.None;
            detailBox.ScrollBars=ScrollBars.Vertical;detailBox.BackColor=Paper;detailBox.ForeColor=Ink;
            detailBox.TabIndex=1;Controls.Add(detailBox);
            ButtonStyle(browse,"",1,false);browse.Surround=Paper;
            browse.Name="browse";path.Name="path";detailBox.Name="details";
            heading.Name="heading";percent.Name="percent";restore.Name="restore";
            ButtonStyle(primary,"",2,true);
            ButtonStyle(secondary,"",3,false);
            ButtonStyle(restore,"",4,false);
            ButtonStyle(launch,"",4,false);
            ButtonStyle(language,"",5,false);
            language.Name="language";
            language.Click+=delegate {
                if(busy)return;
                bool next=!english;
                if(!DisplayLanguage.Select(next)) {
                    InstallDialog.Notify(this,T("ذخیرهٔ زبان انجام نشد. دسترسی به تنظیمات حساب ویندوز را بررسی کنید.",
                        "Could not save the language. Check access to your Windows profile."),true);
                    return;
                }
                SetDisplay(next);
                language.Focus();
            };
            elapsed.Interval=1000;
            elapsed.Tick+=delegate{if(busy)TimeLabel();};
            restore.Click+=delegate {
                if(!busy && restoreAction!=null && InstallDialog.Confirm(this,true))StartInstall(true);
            };
            launch.Click+=delegate{OpenStudio();};
            accessibleBar.TabStop=false;
            accessibleBar.RightToLeftLayout=false;
            Controls.Add(accessibleBar);
            primary.Click+=delegate {if(page==2)Close();else if(page==3)Present(0,"");else StartInstall(false);};
            secondary.Click+=delegate {if(!busy)Close();};
            browse.Click+=delegate {Pick();};
            FormClosing+=delegate(object o,FormClosingEventArgs e){if(busy)e.Cancel=true;};
            AcceptButton=primary;CancelButton=secondary;
            float dpi;
            using(var g=CreateGraphics())dpi=g.DpiX;
            Fit(dpi,Screen.FromControl(this).WorkingArea);
            SetDisplay(english);
        }
        // The caller handles persistence only for an explicit button click.
        internal void SetDisplay(bool en) {
            if(busy)return;
            english=en;
            SuspendLayout();
            try {
                Text=T("نصب Fast Viewshed Studio Ultra","Fast Viewshed Studio Ultra Setup");AccessibleName=Text;
                foreach(Control control in Controls)
                    if(control!=path && control!=finalLocation)control.RightToLeft=Direction;
                language.Text=T("English","فارسی");
                language.RightToLeft=english?RightToLeft.Yes:RightToLeft.No;
                language.AccessibleName=T("Switch to English","تغییر زبان به فارسی")+" (Alt+L)";
                hints.SetToolTip(language,language.AccessibleName);
                hints.SetToolTip(browse,T("انتخاب محل نصب با کلید F4","Choose a location (F4)"));
                path.AccessibleName=fixedPath?T("محل نصب فعلی","Current installation folder"):
                    T("محل نصب را وارد یا انتخاب کنید","Type or browse for a folder");
                hints.SetToolTip(path,fixedPath?selected:T("انتخاب متن مسیر با Ctrl+L","Select the path with Ctrl+L"));
                detailBox.AccessibleName=T("جزئیات نتیجهٔ نصب","Installation details");
                accessibleBar.AccessibleName=T("درصد تکمیل نصب","Installation progress");
                restore.Text=T("بازگردانی","Restore");
                launch.Text=T("اجرای برنامه","Open Studio");
                Arrange();
                Present(page,page==3 && failure!=null?InstallDialog.Problem(failure,english):lastNote);
            } finally {ResumeLayout(true);}
        }

        int U(float x){return (int)Math.Round(x*scale);}
        void Place(Control c,int x,int y,int w,int h,float font,bool bold) {
            c.Bounds=new Rectangle(U(X(x,w)),U(y),U(w),U(h));
            var before=c.Font;
            if(before==null || before.Unit!=GraphicsUnit.Pixel || before.Bold!=bold ||
               Math.Abs(before.Size-font*scale)>0.01f) {
                var prior=c.Tag as Font;
                c.Font=Face(font*scale,bold);c.Tag=c.Font;
                if(prior!=null)prior.Dispose();
            }
        }
        // Layout is calculated from logical coordinates each time. Avoid scaling
        // an already scaled set of bounds when a monitor's DPI changes.
        internal void Fit(float dpi,Rectangle space) {
            float factor=Math.Min((space.Width-24f)/W,(space.Height-66f)/H);
            scale=Math.Max(.62f,Math.Min(dpi/96f,factor));
            SuspendLayout();
            ClientSize=new Size(U(W),U(H));
            Arrange();
            ResumeLayout(false);Invalidate(true);
        }
        void Arrange() {
            Place(language,44,19,124,38,15,true);
            Place(heading,34,65,600,55,31,true);
            Place(intro,38,121,596,57,16,false);
            Place(pathTitle,140,183,494,35,15,true);
            Place(path,208,241,406,32,15,false);
            Place(browse,55,232,138,44,15,true);
            Place(status,42,292,592,page==0 && primary.Enabled?29:61,16,true);
            Place(finalLocation,44,322,590,31,14,false);
            Place(description,44,356,542,page==0?42:96,15,false);
            Place(secondNote,44,400,542,42,15,false);
            Place(percent,42,183,90,35,21,true);
            Place(primary,442,495,192,48,17,true);
            Place(secondary,42,495,112,48,16,true);
            Place(restore,175,495,145,48,16,true);
            Place(launch,42,495,192,48,16,true);
            Place(detailBox,65,233,547,110,15,false);
            accessibleBar.Bounds=new Rectangle(U(X(46,585)),U(239),U(585),U(12));
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==0x02E0 && primary!=null && IsHandleCreated) {
                var area=Screen.FromControl(this).WorkingArea;
                int dpi=(int)(m.WParam.ToInt64() & 0xffff);
                if(dpi>=72)Fit(dpi,area);
                m.Result=IntPtr.Zero;return;
            }
            base.WndProc(ref m);
        }
        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            if(key==(Keys.Alt|Keys.L)){if(!busy)language.PerformClick();return true;}
            if(key==(Keys.Control|Keys.L) && page==0){path.Focus();path.SelectAll();return true;}
            if(key==Keys.F4 && !busy && page==0 && !fixedPath){Pick();return true;}
            if(key==Keys.Escape && !busy){Close();return true;}
            if(key==Keys.Escape && busy)return true;
            return base.ProcessCmdKey(ref msg,key);
        }
        // Editing and language changes never probe a drive or create a folder.
        // The installation worker repeats the full preflight under its mutex.
        void PreviewPath() {
            try {
                string resolved=Platform.Destination(path.Text);
                status.Text=T("مسیر نهایی نصب","Final location")+"    ·    "+Number(resolved.Length)+
                    T(" از "," / ")+Number(Platform.RootLimit)+T(" نویسه"," characters");
                status.Height=U(29);status.ForeColor=Teal;
                finalLocation.Text=resolved;finalLocation.Visible=true;
                hints.SetToolTip(finalLocation,resolved);
                primary.Enabled=true;
            } catch(InvalidDataException ex) {
                status.Height=U(61);status.ForeColor=Alert;
                status.Text=InstallDialog.Problem(ex,english);
                finalLocation.Text="";finalLocation.Visible=false;
                primary.Enabled=false;
            }
            status.AccessibleName=status.Text;
        }
        internal void SelectParent(string location) {
            if(busy || fixedPath)return;
            string changed=Platform.Under(location);
            Platform.Preflight(changed,null);
            selected=changed;path.Text=changed;
            path.SelectionStart=0;path.SelectionLength=0;
            Present(0,"");
        }
        void Pick() {
            try {
                using(var d=new FolderBrowserDialog()) {
                    d.Description=T("پوشهٔ مقصد را انتخاب کنید. برنامه داخل زیرپوشهٔ FVSStudio نصب می‌شود.",
                        "Select a destination. Setup will use the FVSStudio subfolder.");
                    var parent=Path.GetDirectoryName(selected);
                    if(Directory.Exists(parent))d.SelectedPath=parent;
                    if(d.ShowDialog(this)==DialogResult.OK)SelectParent(d.SelectedPath);
                }
            } catch(Exception ex){Fail(ex);}
        }
        void Fail(Exception problem) {
            failure=problem;
            Present(3,InstallDialog.Problem(problem,english));
        }
        string Number(int n) {
            string s=n.ToString(System.Globalization.CultureInfo.InvariantCulture);
            if(english)return s;
            for(int i=0;i<10;i++)s=s.Replace((char)('0'+i),(char)('۰'+i));
            return s;
        }
        internal void Present(int phase,string note) {
            page=phase;busy=page==1;lastNote=note;
            if(page!=3)failure=null;
            language.Enabled=!busy;
            if(!busy){elapsed.Stop();duration.Stop();}
            if(page==0)restoring=false;
            restore.Visible=page==0 && restoreAction!=null;
            launch.Visible=page==2 && !restoring;
            bool ready=page==0, done=page==2, failed=page==3;
            path.Visible=browse.Visible=ready;
            browse.Enabled=!fixedPath && ready;
            primary.Visible=!busy;secondary.Visible=!busy && !done;
            detailBox.Visible=done||failed;
            accessibleBar.Visible=percent.Visible=busy;
            status.Visible=ready||busy;
            if(!ready){status.Height=U(61);finalLocation.Visible=false;primary.Enabled=true;}
            status.ForeColor=Teal;
            secondNote.Visible=ready;
            description.Height=U(ready?42:96);
            if(ready) {
                heading.Text=upgrading?T("ارتقای برنامه","Upgrade Studio"):
                    fixedPath?T("ترمیم برنامه","Repair Studio"):T("محل نصب را انتخاب کنید","Choose a location");
                intro.Text=upgrading?T("نسخهٔ قبلی حفظ می‌شود و تنها یک ورودی برنامه روی دسکتاپ و در منوی شروع می‌ماند.",
                    "Setup keeps a backup and leaves one entry on the desktop and one in Start."):
                    fixedPath?T("از نصب فعلی پیش از جایگزینی پشتیبان گرفته می‌شود.",
                    "Setup will back up the current installation before replacing it."):
                    T("برای این حساب، یک درایو یا پوشه مانند ‎D:\\Apps‎ وارد کنید. پوشهٔ FVSStudio هنگام نصب ساخته می‌شود.",
                    "Enter a local drive or folder, such as D:\\Apps. Setup creates FVSStudio there for this account.");
                pathTitle.Text=path.AccessibleName;
                PreviewPath();
                description.Text=T("نصب آفلاین، دست‌کم ۴ گیگابایت فضای خالی لازم است",
                    "Offline setup requires at least 4 GB of free space");
                secondNote.Text=T("فایل اجرایی روی دسکتاپ و ثبت در فهرست برنامه‌های ویندوز",
                    "Desktop application, Start menu and Installed apps entry");
                primary.Text=upgrading?T("شروع ارتقا","Upgrade"):fixedPath?T("ترمیم","Repair"):T("شروع نصب","Install");
                browse.Text=fixedPath?T("مسیر نصب فعلی","Current folder"):T("انتخاب پوشه","Browse");
            } else if(busy) {
                heading.Text=restoring?T("در حال بازگردانی","Restoring Studio"):
                    upgrading?T("در حال ارتقا","Upgrading Studio"):T("در حال نصب برنامه","Installing Studio");
                intro.Text=T("تا پایان بررسی و ثبت فایل‌ها، این پنجره را باز نگه دارید.",
                    "Keep this window open while Setup checks and registers the files.");
                pathTitle.Text=restoring?T("پیشرفت بازگردانی","Restore progress"):T("پیشرفت نصب","Installation progress");
                step=note;TimeLabel();
                description.Text=T("نصب بدون اینترنت انجام می‌شود. سرعت آماده‌سازی به دیسک و توان رایانه بستگی دارد.",
                    "Setup works offline. Preparation time depends on your computer and disk speed.");
                percent.Text=Number(progress)+T("٪","%");accessibleBar.Value=progress;
            } else {
                heading.Text=done?(restoring?T("بازگردانی انجام شد","Restore complete"):
                    T("نصب با موفقیت انجام شد","Installation complete")):T("عملیات کامل نشد","Setup could not finish");
                intro.Text=done?T("برنامه را از منوی شروع یا فایل اجرایی روی دسکتاپ باز کنید.",
                    "Open Studio from the Start menu or the desktop application."):
                    T("جزئیات زیر را بررسی کنید. پس از رفع مشکل می‌توانید به مرحلهٔ انتخاب مسیر برگردید.",
                    "Review the error below. After fixing it, return to settings and try again.");
                pathTitle.Text=done?(restoring?T("پشتیبان پیش از بازگشت","Backup before restore"):
                    String.IsNullOrEmpty(note)?T("محل نصب","Installation folder"):T("محل نصب و پشتیبان","Installation and backup")):
                    T("جزئیات خطا","Error details");
                detailBox.RightToLeft=done?RightToLeft.No:Direction;
                detailBox.ForeColor=done?Ink:Alert;
                detailBox.Text=done?(restoring?note:Path.Combine(selected,"App")+
                    (String.IsNullOrEmpty(note)?"":"\r\n\r\n"+T("پشتیبان","Backup")+"   \u200e"+note)):note;
                detailBox.SelectionStart=0;
                status.Text="";
                description.Text=done?T("برای اجرای برنامه به مجوز معتبر همین دستگاه نیاز دارید.",
                    "A valid license for this device is required to run Studio."):
                    T("فضای آزاد، دسترسی به پوشه و بسته بودن برنامه را بررسی کنید. پشتیبان‌های قبلی را نگه دارید.",
                    "Check free space and folder permissions, then close Studio. Keep all previous backups.");
                primary.Text=done?T("پایان","Finish"):T("بازگشت به تنظیمات","Back to settings");
            }
            secondary.Text=failed?T("بستن","Close"):T("انصراف","Cancel");
            foreach(var button in new[]{browse,primary,secondary,launch,restore})button.AccessibleName=button.Text;
            status.AccessibleName=status.Text;
            heading.AccessibleName=heading.Text;
            if(!busy)ActiveControl=primary;
            Invalidate(true);
        }
        internal void Report(int value,string message) {
            if(InvokeRequired) {BeginInvoke((Action<int,string>)Report,value,message);return;}
            if(!busy)return;
            progress=Math.Max(0,Math.Min(100,value));
            accessibleBar.Value=progress;accessibleBar.Invalidate();
            percent.Text=Number(progress)+T("٪","%");
            step=message;TimeLabel();
            Invalidate();
        }
        void StartInstall(bool rollback) {
            if(busy || page!=0 || InstallAction==null || !primary.Enabled)return;
            if(!fixedPath && !rollback) {
                try { selected=Platform.Under(path.Text); }
                catch(Exception ex) { Result=1;Fail(ex);return; }
            }
            restoring=rollback;
            var action=rollback?restoreAction:InstallAction;
            if(action==null)return;
            duration.Restart();elapsed.Start();progress=0;Present(1,T("بررسی مسیر و فضای دیسک","Checking destination and disk space"));
            string location=selected;
            var worker=new Thread(new ThreadStart(delegate {
                try {
                    string saved=action(location,Report);
                    BeginInvoke(new Action(delegate {Result=0;Present(2,saved);}));
                } catch(Exception ex) {
                    BeginInvoke(new Action(delegate {Result=1;Fail(ex);}));
                }
            }));
            worker.SetApartmentState(ApartmentState.STA);
            worker.Start();
        }
        void DrawText(Graphics g,string text,int x,int y,int w,int h,float size,Color color,bool bold,TextFormatFlags flags) {
            using(var f=Face(scale*size,bold)) TextRenderer.DrawText(g,text,f,
                new Rectangle(U(X(x,w)),U(y),U(w),U(h)),color,flags|TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix);
        }
        void Surface(Graphics g,int x,int y,int w,int h,int rad,Color color) {
            using(var b=new SolidBrush(color))
            using(var p=Shape(new RectangleF(U(X(x,w)),U(y),U(w),U(h)),U(rad)))g.FillPath(b,p);
        }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e);
            var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
            var ltr=TextFormatFlags.Left|TextFormatFlags.VerticalCenter;
            var native=english?ltr:Rtl;
            var center=TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter;
            int left=U(X(Rail,W-Rail));
            var railArea=new Rectangle(left,0,U(W-Rail),U(H));
            using(var wash=new LinearGradientBrush(new Point(0,0),new Point(0,U(H)),
                    Color.FromArgb(16,22,29),Color.FromArgb(21,48,53)))
                g.FillRectangle(wash,railArea);
            var state=g.Save();
            g.SetClip(railArea);
            using(var pen=new Pen(Color.FromArgb(49,100,224,195),Math.Max(1f,scale))) {
                for(int i=0;i<19;i++) {
                    float y=426+i*9;
                    g.DrawBezier(pen,U(X(638)),U(y+i*2),U(X(767)),U(y-20-i*4),U(X(789)),U(y+152-i*3),U(X(967)),U(y-36));
                }
            }
            g.Restore(state);
            if(mark!=null)using(var image=mark.ToBitmap()) {
                g.InterpolationMode=InterpolationMode.HighQualityBicubic;
                g.DrawImage(image,new Rectangle(U(X(855,47)),U(31),U(47),U(47)));
            }
            DrawText(g,"Fast Viewshed",700,34,145,26,19,Ink,true,ltr);
            DrawText(g,"STUDIO  ULTRA",700,59,145,19,12,Teal,true,ltr);
            int active=page==3?1:page;
            for(int i=0;i<3;i++) {
                int y=146+i*82;
                if(i==active)Surface(g,694,y-10,224,70,14,Color.FromArgb(32,100,224,195));
                if(i<2)using(var pen=new Pen(Color.FromArgb(85,183,225,221),U(1)))
                    g.DrawLine(pen,U(X(882)),U(y+45),U(X(882)),U(y+84));
                bool error=page==3&&i==1;
                var circle=error?Alert:i<=active?Teal:Color.FromArgb(55,74,89);
                Surface(g,865,y+5,34,34,17,circle);
                DrawText(g,error?"!":(i<active?"✓":Number(i+1)),865,y+4,34,34,17,i<=active?Canvas:Ink,true,center);
                DrawText(g,T(stagesFa[i],stagesEn[i]),705,y-6,145,32,17,Ink,true,native);
                DrawText(g,error?T("نیاز به بررسی","Action required"):T(detailsFa[i],detailsEn[i]),
                    702,y+24,148,24,12.5f,Muted,false,native);
            }
            DrawText(g,"3.7.4    /    WINDOWS x64",706,503,199,31,13,Ink,true,ltr);
            DrawText(g,T("نصب آفلاین","Offline setup"),414,22,218,32,15,Teal,true,native);
            if(page==0 || page>=2)Surface(g,44,219,590,page==0?70:138,12,Paper);
            if(page==0) {
                foreach(int y in new[]{377,421}) {
                    Surface(g,599,y-12,25,25,13,Color.FromArgb(32,66,66));
                    DrawText(g,"✓",599,y-13,25,25,14,Teal,true,center);
                }
            }
            using(var rule=new Pen(Line,Math.Max(1,scale)))g.DrawLine(rule,U(X(0)),U(469),U(X(Rail)),U(469));
        }
        protected override void Dispose(bool disposing) {
            if(disposing) {
                elapsed.Dispose();hints.Dispose();if(mark!=null)mark.Dispose();
                foreach(Control c in Controls) {
                    var font=c.Tag as Font;
                    if(font!=null){c.Tag=null;font.Dispose();}
                }
            }
            base.Dispose(disposing);
        }
    }
}
