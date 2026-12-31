using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Windows.Forms;

namespace Studio {
    // A separate acknowledgement, defaulting to Cancel, for each irreversible action.
    internal sealed class IssuerConfirm : Form {
        readonly Button approve=new Button(), cancel=new Button();
        readonly CheckBox agree=new CheckBox();
        internal IssuerConfirm(Form owner,string title,string explanation,string prompt,bool create) {
            AutoScaleMode=AutoScaleMode.None;StartPosition=FormStartPosition.CenterParent;
            Icon=owner.Icon;Text=title;ShowInTaskbar=false;FormBorderStyle=FormBorderStyle.FixedDialog;
            MaximizeBox=MinimizeBox=false;BackColor=Color.White;
            var area=Screen.FromControl(owner).WorkingArea;
            float s=Math.Max(.70f,Math.Min(owner.ClientSize.Width/936f,Math.Min((area.Width-44)/600f,(area.Height-80)/365f)));
            ClientSize=new Size((int)(600*s),(int)(365*s));
            Font=new Font("Segoe UI",16*s,FontStyle.Regular,GraphicsUnit.Pixel);
            var heading=new Label{Text=title,ForeColor=OwnerWindow.Ink,Font=new Font("Segoe UI",21*s,FontStyle.Bold,GraphicsUnit.Pixel)};
            var label=new TextBox{Text=explanation,ForeColor=OwnerWindow.Ink,BackColor=Color.White,
                Multiline=true,ReadOnly=true,TabStop=true,BorderStyle=BorderStyle.None,ScrollBars=ScrollBars.Vertical};
            agree.Text=create?"می‌دانم مجوزهای قبلی با این هویت جدید کار نمی‌کنند.":"درخواست دستگاه و مشخصات گیرنده را بررسی کرده‌ام.";
            agree.ForeColor=OwnerWindow.Ink;
            approve.Text=prompt;approve.BackColor=OwnerWindow.Sea;approve.ForeColor=Color.White;
            approve.Enabled=false;approve.DialogResult=DialogResult.Yes;
            cancel.Text="انصراف";cancel.BackColor=OwnerWindow.Mist;cancel.ForeColor=OwnerWindow.Ink;
            cancel.DialogResult=DialogResult.Cancel;
            agree.CheckedChanged+=delegate{approve.Enabled=agree.Checked;};
            int i=0;
            foreach(Control item in new Control[]{heading,label,agree,cancel,approve}) {
                item.RightToLeft=RightToLeft.Yes;
                item.TabIndex=i++;
                if(item is Button)((Button)item).FlatStyle=FlatStyle.Flat;
                Controls.Add(item);
            }
            heading.SetBounds((int)(24*s),(int)(18*s),(int)(552*s),(int)(43*s));
            label.SetBounds((int)(24*s),(int)(68*s),(int)(552*s),(int)(154*s));
            agree.SetBounds((int)(24*s),(int)(224*s),(int)(552*s),(int)(50*s));
            cancel.SetBounds((int)(24*s),(int)(294*s),(int)(138*s),(int)(46*s));
            approve.SetBounds((int)(305*s),(int)(294*s),(int)(271*s),(int)(46*s));
            CancelButton=cancel;AcceptButton=cancel;
            Shown+=delegate{cancel.Focus();};
        }
    }

    internal sealed class IssuerView : Form {
        const int W=936,H=618;
        float scale;
        readonly OwnerWindow workspace;
        readonly ToolTip hints=new ToolTip();
        IssuerVault owner;
        IssueRequest request;
        readonly Label title=new Label(),name=new Label(),sub=new Label(),first=new Label(),
            second=new Label(),identity=new Label(),note=new Label(),target=new Label(),person=new Label(),
            term=new Label(),pathTitle=new Label(),state=new Label();
        readonly Button prior=new Button(),local=new Button(),create=new Button(),send=new Button(),
            pick=new Button(),browse=new Button(),issue=new Button(),close=new Button();
        readonly CheckBox unlimited=new CheckBox();
        readonly TextBox customer=new TextBox(),destination=new TextBox();
        readonly NumericUpDown days=new NumericUpDown();
        internal IssuerView(OwnerWindow parent,IssuerVault selected) {
            workspace=parent;Icon=parent.Icon;Text=Product.Name+"   •   صدور لایسنس";
            AutoScaleMode=AutoScaleMode.None;StartPosition=FormStartPosition.CenterParent;
            ShowInTaskbar=false;MaximizeBox=false;FormBorderStyle=FormBorderStyle.FixedSingle;
            DoubleBuffered=true;BackColor=OwnerWindow.Mist;
            Caption(title,"صدور لایسنس آفلاین",Color.White,true,false);
            Caption(name,"Fast Viewshed",Color.White,false,false);
            Caption(sub,"STUDIO ULTRA     /     "+Product.Version,Color.FromArgb(129,230,214),false,false);
            Caption(first,"۱   هویت صادرکننده",OwnerWindow.Ink);
            Caption(identity,"برای مشتری قبلی، پوشهٔ کلیدهای اصلی را در همان حساب ویندوز باز کنید.",OwnerWindow.Muted);
            Caption(note,"هویت تازه فقط برای نصب‌های جدید است. کلید خصوصی نزد شما می‌ماند.",OwnerWindow.Muted);
            Caption(second,"۲   مجوز مشتری",OwnerWindow.Ink);
            Caption(target,"درخواست را از دستگاه مشتری بگیرید.",OwnerWindow.Muted);
            Caption(person,"نام مشتری",OwnerWindow.Ink);
            Caption(term,"تعداد روز از اولین فعال‌سازی",OwnerWindow.Ink);
            Caption(pathTitle,"ذخیرهٔ مجوز  •  بیرون از پوشهٔ کیت",OwnerWindow.Ink);
            Caption(state,"کلید عمومی تنها برای ساخت است. صدور به کلید خصوصی همان هویت نیاز دارد.",OwnerWindow.Muted);
            ActionButton(prior,"انتخاب پوشهٔ صادرکنندهٔ قبلی",0,true);
            ActionButton(local,"باز کردن هویت محلی",1,false);
            ActionButton(create,"ایجاد هویت تازه…",2,false);
            ActionButton(send,"استفاده در ساخت نصب‌کننده",3,true);
            ActionButton(pick,"انتخاب درخواست دستگاه",4,false);
            Entry(customer,"نام مشتری",5);customer.MaxLength=160;
            Entry(days,"تعداد روز",6);days.Minimum=1;days.Maximum=36500;days.Value=30;
            days.TextAlign=HorizontalAlignment.Center;days.RightToLeft=RightToLeft.No;
            Entry(unlimited,"نامحدود",7);unlimited.Text="نامحدود";unlimited.ForeColor=OwnerWindow.Ink;
            Entry(destination,"مسیر فایل مجوز",8);destination.RightToLeft=RightToLeft.No;
            ActionButton(browse,"انتخاب مسیر",9,false);
            ActionButton(issue,"صدور و ذخیره…",10,true);
            ActionButton(close,"بازگشت",11,false);
            hints.SetToolTip(prior,@"License_OwnerData");
            hints.SetToolTip(pick,"*.fvrequest");
            hints.SetToolTip(send,"فقط تأییدکنندهٔ عمومی به فرم ساخت منتقل می‌شود.");
            close.DialogResult=DialogResult.Cancel;CancelButton=close;
            prior.Click+=delegate {
                using(var dialog=new FolderBrowserDialog {Description="پوشهٔ License_OwnerData یا پوشهٔ اصلی کیت قبلی را انتخاب کنید.",ShowNewFolderButton=false})
                    if(dialog.ShowDialog(this)==DialogResult.OK) OpenFolder(dialog.SelectedPath);
            };
            local.Click+=delegate{OpenFolder(IssuerVault.Home);};
            create.Click+=delegate{CreateLocal();};
            send.Click+=delegate{UseForBuild();};
            pick.Click+=delegate {
                using(var dialog=new OpenFileDialog {Title="درخواست فعال‌سازی مشتری",Filter="Fast Viewshed|*.fvrequest",CheckFileExists=true,RestoreDirectory=true,AddExtension=true})
                    if(dialog.ShowDialog(this)==DialogResult.OK) SelectRequest(dialog.FileName);
            };
            browse.Click+=delegate{
                using(var dialog=new SaveFileDialog {Title="ذخیرهٔ فایل مجوز مشتری",DefaultExt="fvlicense",
                    Filter="Fast Viewshed|*.fvlicense",AddExtension=true,OverwritePrompt=false,RestoreDirectory=true,
                    InitialDirectory=Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),FileName="License-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".fvlicense"})
                    if(dialog.ShowDialog(this)==DialogResult.OK)destination.Text=dialog.FileName;
            };
            issue.Click+=delegate{WriteLicense();};
            unlimited.CheckedChanged+=delegate{RefreshControls();};
            customer.TextChanged+=delegate{RefreshControls();};
            destination.TextChanged+=delegate{RefreshControls();};
            using(var g=CreateGraphics())Fit(g.DpiX,Screen.FromControl(this).WorkingArea);
            if(selected!=null)OpenFolder(selected.Folder);else RefreshControls();
        }
        void Entry(Control c,string caption,int tab) {
            c.AccessibleName=caption;c.RightToLeft=RightToLeft.Yes;c.BackColor=Color.White;
            c.ForeColor=OwnerWindow.Ink;c.TabIndex=tab;Controls.Add(c);
        }
        void Caption(Label c,string text,Color color,bool rtl=true,bool paper=true) {
            Entry(c,text,20);c.Text=text;c.UseMnemonic=false;c.ForeColor=color;
            c.BackColor=paper?Color.White:Color.Transparent;
            c.RightToLeft=rtl?RightToLeft.Yes:RightToLeft.No;c.TextAlign=ContentAlignment.MiddleLeft;
            c.AutoEllipsis=true;
        }
        void ActionButton(Button b,string text,int tab,bool primary) {
            Entry(b,text,tab);b.Text=text;b.Cursor=Cursors.Hand;
            b.FlatStyle=FlatStyle.Flat;b.UseVisualStyleBackColor=false;
            b.BackColor=primary?OwnerWindow.Sea:Color.White;b.ForeColor=primary?Color.White:OwnerWindow.Sea;
            b.FlatAppearance.BorderColor=primary?OwnerWindow.Sea:Color.FromArgb(183,207,218);
        }
        int U(float n){return (int)Math.Round(n*scale);}
        void Place(Control c,int x,int y,int w,int h,int size=15,bool bold=false) {
            c.Bounds=new Rectangle(U(x),U(y),U(w),U(h));
            c.Font=new Font("Segoe UI",Math.Max(10,size*scale),bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
        }
        internal void Fit(float dpi,Rectangle available) {
            scale=Math.Max(.65f,Math.Min(dpi/96f,Math.Min((available.Width-24f)/W,(available.Height-64f)/H)));
            SuspendLayout();ClientSize=new Size(U(W),U(H));
            Place(name,87,13,321,34,23,true);Place(sub,89,45,321,25,13,true);
            Place(title,452,18,441,49,23,true);
            Place(first,573,113,312,37,18,true);Place(identity,573,152,312,66);
            Place(prior,573,225,312,42,15,true);Place(local,573,277,312,43,15,true);
            Place(create,573,330,312,40,14,true);Place(note,573,377,312,58,14);
            Place(send,573,446,312,43,15,true);
            Place(second,47,113,450,37,18,true);
            Place(pick,47,159,450,41,15,true);Place(target,47,203,450,44,14);
            Place(person,47,249,450,27,14,true);Place(customer,47,281,450,36,17);
            Place(term,220,322,277,25,14,true);Place(days,287,353,210,34,17);
            Place(unlimited,47,345,198,43,16,true);
            Place(pathTitle,47,407,450,27,14,true);Place(browse,47,440,117,42,14,true);
            Place(destination,176,445,321,32,16);
            Place(issue,716,547,196,48,17,true);Place(close,24,547,118,48,15,true);
            Place(state,159,534,534,72,15);
            ResumeLayout(false);Invalidate(true);
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==0x02E0 && IsHandleCreated && workspace!=null)
                Fit((int)(m.WParam.ToInt64()&65535),Screen.FromControl(this).WorkingArea);
            base.WndProc(ref m);
        }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e);var g=e.Graphics;
            using(var b=new LinearGradientBrush(new Rectangle(0,0,ClientSize.Width,U(87)),OwnerWindow.Ink,Color.FromArgb(10,77,83),0f))
                g.FillRectangle(b,0,0,ClientSize.Width,U(86));
            g.FillRectangle(Brushes.White,U(24),U(102),U(497),U(410));
            g.FillRectangle(Brushes.White,U(548),U(102),U(364),U(410));
            g.FillRectangle(Brushes.White,0,U(525),ClientSize.Width,U(93));
            if(Icon!=null)g.DrawIcon(Icon,new Rectangle(U(25),U(20),U(46),U(46)));
        }
        void Status(string text,bool failed=false) {
            state.ForeColor=failed?OwnerWindow.Error:OwnerWindow.Sea;
            state.Text=state.AccessibleName=text;hints.SetToolTip(state,text);
        }
        void Problem(Exception error) {
            var known=error as IssuerError;
            Status(known==null?"عملیات انجام نشد. مسیر، دسترسی حساب و نام تازهٔ فایل را بررسی کنید.":known.Message,true);
        }
        void ResetRequest() {
            request=null;customer.Clear();destination.Clear();unlimited.Checked=false;days.Value=30;
            target.Text="درخواست دستگاه همان مشتری را انتخاب کنید.";hints.SetToolTip(target,"");
        }
        void RefreshControls() {
            bool active=owner!=null, ready=request!=null && active;
            send.Enabled=pick.Enabled=active;
            customer.Enabled=destination.Enabled=unlimited.Enabled=browse.Enabled=ready;
            days.Enabled=ready && !unlimited.Checked;
            create.Enabled=!active;
            issue.Enabled=ready && !String.IsNullOrWhiteSpace(customer.Text) && !String.IsNullOrWhiteSpace(destination.Text);
        }
        internal void OpenFolder(string folder) {
            owner=null;ResetRequest();
            try {
                owner=IssuerVault.Existing(folder);
                identity.Text="صادرکننده تأیید شد   •   "+owner.KeyId.Substring(0,16);
                hints.SetToolTip(identity,owner.KeyId);
                Status("برای ساخت، «استفاده در ساخت نصب‌کننده» را بزنید. برای صدور، درخواست مشتری را انتخاب کنید.");
            } catch(Exception e) {
                identity.Text="هویتی باز نشد.";hints.SetToolTip(identity,"");Problem(e);
            }
            RefreshControls();
        }
        void CreateLocal() {
            if(owner!=null)return;
            try {
                using(var modal=new IssuerConfirm(this,"ایجاد صادرکنندهٔ مستقل",
                    "اگر قبلاً مشتری دارید، انصراف را بزنید و پوشهٔ اصلی را باز کنید.\r\n"+
                    "هویت جدید فقط برای نصب‌هایی است که از این پس با کلید عمومی آن می‌سازید. درخواست و مجوز قبلی با آن سازگار نیست.\r\n"+
                    "کلید به همین حساب ویندوز وابسته است. تغییر یا از دست دادن حساب می‌تواند دسترسی شما را از بین ببرد.",
                    "تأیید و ایجاد هویت جدید",true)) {
                    if(modal.ShowDialog(this)!=DialogResult.Yes)return;
                }
                UseWaitCursor=true;
                var made=IssuerVault.CreateLocal(true);
                OpenFolder(made.Folder);
            } catch(Exception e){Problem(e);}
            finally{UseWaitCursor=false;}
        }
        void UseForBuild() {
            if(owner==null)return;
            try {
                workspace.AttachOwner(owner);
                DialogResult=DialogResult.OK;Close();
            } catch(Exception e){Problem(e);}
        }
        internal void SelectRequest(string file) {
            if(owner==null)return;
            ResetRequest();
            try {
                request=IssueRequest.Read(file,owner.KeyId);
                target.Text="شناسهٔ دستگاه   •   "+request.Device.Substring(0,16)+"   •   "+request.Macs.Length+" شناسهٔ شبکه";
                hints.SetToolTip(target,request.Device);
                Status("درخواست امضا نشده است. هویت مشتری و شناسهٔ دستگاه را پیش از صدور بررسی کنید.");
            } catch(Exception ex){Problem(ex);}
            RefreshControls();
        }
        void WriteLicense() {
            if(!issue.Enabled)return;
            try {
                string who=IssuerVault.Customer(customer.Text);
                int? duration=unlimited.Checked?(int?)null:Decimal.ToInt32(days.Value);
                string termLabel=duration.HasValue?duration.Value.ToString()+" روز از اولین فعال‌سازی":"نامحدود";
                string path=destination.Text.Trim();
                IssuerError.Need(Path.IsPathRooted(path) && path.Length>3 && path[1]==':' && path[2]=='\\',
                    "با «انتخاب مسیر» محل ذخیرهٔ فایل مجوز را مشخص کنید.");
                using(var modal=new IssuerConfirm(this,"صدور مجوز برای همین دستگاه",
                    "مشتری   •   "+who+"\r\nمدت   •   "+termLabel+
                    "\r\nدستگاه   •   "+request.Device.Substring(0,16)+"\r\nصادرکننده   •   "+owner.KeyId.Substring(0,16),
                    "تأیید و ذخیرهٔ مجوز",false)) {
                    if(modal.ShowDialog(this)!=DialogResult.Yes)return;
                }
                owner.Issue(request,who,duration,path);
                ResetRequest();RefreshControls();
                Status("مجوز ذخیره شد. فقط فایل ‎.fvlicense را خصوصی به همین مشتری بدهید.");
            } catch(Exception ex){Problem(ex);}
        }
        protected override void Dispose(bool disposing) {
            if(disposing)hints.Dispose();
            base.Dispose(disposing);
        }
    }
}
