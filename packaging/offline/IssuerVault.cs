// Local offline issuer. The owner is the only actor who can create or open a signing identity.
// These types are compiled into Build.exe only. They never enter the customer payload.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Studio {
    internal sealed class IssuerError : Exception {
        internal IssuerError(string message):base(message) {}
        internal static void Need(bool value,string message) { if(!value)throw new IssuerError(message); }
    }

    // Accept exactly the schema written by LicenseGuard.request. Its keys and values
    // are ASCII literals, never free text. Do not silently coerce or merge JSON members.
    internal sealed class IssueRequest {
        internal readonly string Device,KeyId;
        internal readonly string[] Macs;
        internal readonly string Source,Checksum;
        static string Bad { get { return DisplayLanguage.Pick("درخواست معتبر نیست. فایل ‎.fvrequest را دوباره از برنامهٔ مشتری ذخیره کنید.","Invalid request. Export a new .fvrequest from the customer app."); } }
        sealed class Document {
            readonly string text;
            int cursor;
            public Document(string json) { text=json; }
            void Space() {
                while(cursor<text.Length && " \t\r\n".IndexOf(text[cursor])>=0)cursor++;
            }
            public bool Take(char value) {
                Space();
                if(cursor==text.Length || text[cursor]!=value)return false;
                ++cursor;return true;
            }
            public void Require(char value){IssuerError.Need(Take(value),Bad);}
            public void End(){Space();IssuerError.Need(cursor==text.Length,Bad);}
            public string Word() {
                Require('"');
                int first=cursor;
                while(cursor<text.Length && text[cursor]!='"') {
                    char c=text[cursor++];
                    IssuerError.Need((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_',Bad);
                }
                int count=cursor-first;Require('"');
                IssuerError.Need(count>0 && count<=64,Bad);
                return text.Substring(first,count);
            }
            public string Hash() {
                string value=Word();
                IssuerError.Need(Regex.IsMatch(value,@"\A[0-9a-f]{64}\z"),Bad);return value;
            }
        }
        IssueRequest(string path,byte[] raw,string expected) {
            Source=path;Checksum=Product.Hash(raw);
            string value=Product.Utf8.GetString(raw);
            var d=new Document(value.StartsWith("\ufeff",StringComparison.Ordinal)?value.Substring(1):value);
            var seen=new HashSet<string>(StringComparer.Ordinal);
            var ids=new List<string>();
            d.Require('{');
            do {
                string field=d.Word();IssuerError.Need(seen.Add(field),Bad);d.Require(':');
                switch(field) {
                  case "version":d.Require('2');break;
                  case "product":IssuerError.Need(d.Word()=="FastViewshed",Bad);break;
                  case "activation_mode":IssuerError.Need(d.Word()=="first_activation",Bad);break;
                  case "device_id":Device=d.Hash();break;
                  case "key_id":KeyId=d.Hash();break;
                  case "mac_ids":
                    d.Require('[');
                    if(!d.Take(']')) {
                        do {
                            string id=d.Hash();
                            IssuerError.Need(ids.Count<64 && !ids.Contains(id),Bad);
                            ids.Add(id);
                        } while(d.Take(','));
                        d.Require(']');
                    }
                    break;
                  default:throw new IssuerError(Bad);
                }
            } while(d.Take(','));
            d.Require('}');d.End();
            IssuerError.Need(seen.Count==6,Bad);
            IssuerError.Need(KeyId==expected,DisplayLanguage.Pick("درخواست به صادرکنندهٔ دیگری تعلق دارد. هویت اصلی صدور را انتخاب کنید.","Request belongs to another issuer. Select the original identity."));
            Macs=ids.ToArray();
        }
        internal static IssueRequest Read(string path,string expected) {
            try {
                string file=Path.GetFullPath(path);
                IssuerError.Need(String.Equals(Path.GetExtension(file),".fvrequest",StringComparison.OrdinalIgnoreCase),Bad);
                return new IssueRequest(file,Product.ReadSmall(file,32768),expected);
            } catch (IssuerError) {throw;} catch(Exception){throw new IssuerError(Bad);}
        }
    }

    internal sealed class IssuerVault {
        const string PublicName="public_key.json", ProtectedName="Private_Key.dpapi";
        static string Missing { get { return DisplayLanguage.Pick("پوشهٔ License_OwnerData باید هر دو فایل اصلی را داشته باشد. با کلید عمومی تنها نمی‌توان مجوز صادر کرد.","License_OwnerData needs both original files. A public key alone cannot issue licenses."); } }
        static string Locked { get { return DisplayLanguage.Pick("کلید باز نشد. در همان حساب و ویندوز اصلی پوشهٔ معتبر را انتخاب کنید. هیچ هویتی جایگزین نشد.","Cannot unlock key. Use the original Windows account and PC. No identity replaced."); } }
        static string Changed { get { return DisplayLanguage.Pick("کلیدهای این پوشه با هویت انتخاب‌شده یکسان نیستند. عملیات متوقف شد.","These keys do not match the selected identity. Stopped."); } }
        const string DataName="License_OwnerData";
        internal readonly string Folder,KeyId;
        internal string PublicFile { get{return Path.Combine(Folder,PublicName);} }
        internal static string Home {get{return Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "FastViewshedStudio","Issuer",DataName);}}
        static JavaScriptSerializer Json(){return new JavaScriptSerializer{MaxJsonLength=32768,RecursionLimit=6};}
        static byte[] Public(RSACryptoServiceProvider rsa) {
            RSAParameters parts=rsa.ExportParameters(false);
            return Branding.PublicOnly(Product.Utf8.GetBytes(Json().Serialize(new {
                version=1,product="FastViewshed",algorithm="RSA3072-SHA256",
                modulus=Convert.ToBase64String(parts.Modulus),exponent=Convert.ToBase64String(parts.Exponent)
            })));
        }
        internal static string Identity(byte[] bytes) {
            byte[] safe=Branding.PublicOnly(bytes);
            var data=Json().Deserialize<Dictionary<string,string>>(Product.Utf8.GetString(safe));
            return Product.Hash(Encoding.ASCII.GetBytes(data["modulus"]+":"+data["exponent"]));
        }
        static bool ContainsFile(string folder,string file) {
            string parent=Path.GetFullPath(folder).TrimEnd('\\')+"\\";
            return Path.GetFullPath(file).StartsWith(parent,StringComparison.OrdinalIgnoreCase);
        }
        static void SafeFolder(string dir) {
            Product.LocalOnly(dir);
            IssuerError.Need(!ContainsFile(Offline.Root,dir) &&
                !ContainsFile(dir,Offline.Root) && new DriveInfo(Path.GetPathRoot(dir)).DriveType==DriveType.Fixed,
                DisplayLanguage.Pick("پوشهٔ صدور باید روی دیسک محلی و جدا از کیت و فایل‌های مشتری باشد.","Keep the issuer folder on a local disk, separate from the kit and customer files."));
        }
        static RSACryptoServiceProvider Provider() {
            var csp=new CspParameters(24){Flags=CspProviderFlags.CreateEphemeralKey};
            return new RSACryptoServiceProvider(3072,csp){PersistKeyInCsp=false};
        }
        // Old kits used DPAPI CurrentUser, null entropy, and UTF-8 RSA XML.
        // There is no plaintext key file, key export command, fallback identity or recovery path.
        RSACryptoServiceProvider Unlock() {
            RSACryptoServiceProvider key=null;
            byte[] plain=null;
            try {
                SafeFolder(Folder);
                var file=Path.Combine(Folder,ProtectedName);
                IssuerError.Need(File.Exists(file) && File.Exists(PublicFile),Missing);
                IssuerError.Need(Identity(Product.ReadSmall(PublicFile,8192))==KeyId,Changed);
                var blob=Product.ReadSmall(file,65536);
                plain=ProtectedData.Unprotect(blob,null,DataProtectionScope.CurrentUser);
                key=Provider();
                key.FromXmlString(Product.Utf8.GetString(plain));
                IssuerError.Need(!key.PublicOnly && key.KeySize==3072 && Identity(Public(key))==KeyId,Changed);
                var accepted=key;key=null;return accepted;
            } catch(IssuerError){throw;}catch(Exception){throw new IssuerError(Locked);}
            finally {
                if(plain!=null)Array.Clear(plain,0,plain.Length);
                if(key!=null)key.Dispose();
            }
        }
        IssuerVault(string folder,string key) {Folder=folder;KeyId=key;}
        internal static IssuerVault Existing(string location) {
            try {
                string dir=Path.GetFullPath(location).TrimEnd('\\');
                if(!String.Equals(Path.GetFileName(dir),DataName,StringComparison.OrdinalIgnoreCase) &&
                   !File.Exists(Path.Combine(dir,PublicName)) && Directory.Exists(Path.Combine(dir,DataName)))
                    dir=Path.Combine(dir,DataName);
                SafeFolder(dir);
                string file=Path.Combine(dir,PublicName);
                IssuerError.Need(File.Exists(file) && File.Exists(Path.Combine(dir,ProtectedName)),Missing);
                var owner=new IssuerVault(dir,Identity(Product.ReadSmall(file,8192)));
                using(owner.Unlock())return owner;
            } catch(IssuerError){throw;}catch(Exception){throw new IssuerError(Locked);}
        }
        // Called only after explicit opt-in. Home is separate from both the kit and the application.
        internal static IssuerVault CreateLocal(bool acknowledged) {
            IssuerError.Need(acknowledged,DisplayLanguage.Pick("برای ایجاد هویت جداگانه، تأیید آگاهانه لازم است.","Creating an independent identity requires your explicit approval."));
            string folder=Home;
            SafeFolder(folder);
            IssuerError.Need(!Directory.Exists(folder) && !File.Exists(folder),
                DisplayLanguage.Pick("پوشهٔ محلی از قبل وجود دارد. از «باز کردن هویت محلی» استفاده کنید. هیچ فایلی جایگزین نشد.","Local identity folder exists. Use “Open local identity”. No files replaced."));
            string parent=Path.GetDirectoryName(folder);
            Directory.CreateDirectory(parent);
            string stage=Path.Combine(parent,".new-"+Guid.NewGuid().ToString("N"));
            byte[] plain=null;
            try {
                var security=new DirectorySecurity();
                security.SetAccessRuleProtection(true,false);
                using(var account=WindowsIdentity.GetCurrent())
                    security.AddAccessRule(new FileSystemAccessRule(account.User,FileSystemRights.FullControl,
                        InheritanceFlags.ContainerInherit|InheritanceFlags.ObjectInherit,PropagationFlags.None,AccessControlType.Allow));
                Directory.CreateDirectory(stage,security);
                Product.LocalOnly(stage);
                using(var rsa=Provider()) {
                    plain=Product.Utf8.GetBytes(rsa.ToXmlString(true));
                    byte[] blob=ProtectedData.Protect(plain,null,DataProtectionScope.CurrentUser);
                    Product.WriteNew(Path.Combine(stage,ProtectedName),blob);
                    Product.WriteNew(Path.Combine(stage,PublicName),Public(rsa));
                }
                Existing(stage);
                // Atomic same-parent commit. An existing or partial identity is never overwritten.
                Directory.Move(stage,folder);
                return Existing(folder);
            } finally {
                if(plain!=null)Array.Clear(plain,0,plain.Length);
                if(Directory.Exists(stage) && !Product.Reparse(stage)) {
                    foreach(string name in new[]{ProtectedName,PublicName}) {
                        string item=Path.Combine(stage,name);
                        if(File.Exists(item) && !Product.Reparse(item))File.Delete(item);
                    }
                    if(Directory.GetFileSystemEntries(stage).Length==0)Directory.Delete(stage);
                }
            }
        }
        internal static string Customer(string raw) {
            string clean=(raw??"").Trim();
            IssuerError.Need(clean.Length>=1 && clean.Length<=160 &&
                !Regex.IsMatch(clean,@"[\p{Cc}\u202a-\u202e\u2066-\u2069]"),DisplayLanguage.Pick("نام مشتری را در یک سطر با حداکثر ۱۶۰ نویسه وارد کنید.","Enter a single-line name of up to 160 characters."));
            Product.Utf8.GetByteCount(clean);
            return clean;
        }
        internal void Issue(IssueRequest request,string customer,int? days,string output) {
            IssuerError.Need(request!=null && request.KeyId==KeyId,Changed);
            customer=Customer(customer);
            IssuerError.Need(!days.HasValue || (days.Value>=1 && days.Value<=36500),DisplayLanguage.Pick("مدت باید بین ۱ و ۳۶۵۰۰ روز باشد.","Choose between 1 and 36,500 days."));
            var target=Path.GetFullPath(output);
            var dir=Path.GetDirectoryName(target);
            Product.LocalOnly(target);
            IssuerError.Need(Directory.Exists(dir) && !ContainsFile(Offline.Root,target) && !ContainsFile(Folder,target)
                && !ContainsFile(Home,target) && !Path.GetFileName(target).Contains(":") &&
                String.Equals(Path.GetExtension(target),".fvlicense",StringComparison.OrdinalIgnoreCase) &&
                !File.Exists(target) && !Directory.Exists(target),
                DisplayLanguage.Pick("برای فایل ‎.fvlicense نام تازه‌ای بیرون از کیت و پوشهٔ کلیدها انتخاب کنید.","Choose a new .fvlicense file outside the kit and key folders."));
            var last=IssueRequest.Read(request.Source,KeyId);
            IssuerError.Need(request.Checksum==last.Checksum,DisplayLanguage.Pick("درخواست تغییر کرده است. آن را دوباره بررسی کنید.","Request has changed. Review it again."));
            var payload=Product.Utf8.GetBytes(Json().Serialize(new {
                version=2,product="FastViewshed",key_id=KeyId,device_id=last.Device,mac_ids=last.Macs,
                customer=customer,license_id=Guid.NewGuid().ToString("N"),activation_mode="first_activation",duration_days=days
            }));
            byte[] signature;
            using(var key=Unlock()) {
                signature=key.SignData(payload,HashAlgorithmName.SHA256,RSASignaturePadding.Pkcs1);
                IssuerError.Need(key.VerifyData(payload,signature,HashAlgorithmName.SHA256,RSASignaturePadding.Pkcs1),
                    DisplayLanguage.Pick("کنترل امضای مجوز ناموفق بود.","License signature verification failed."));
            }
            var doc=Product.Utf8.GetBytes(Json().Serialize(new {
                payload=Convert.ToBase64String(payload),signature=Convert.ToBase64String(signature)
            }));
            IssuerError.Need(doc.Length<=32768,DisplayLanguage.Pick("اندازهٔ مجوز نامعتبر است.","Invalid license size."));
            string stage=Path.Combine(dir,".fvs-"+Guid.NewGuid().ToString("N")+".tmp");
            try {
                Product.WriteNew(stage,doc);
                Product.CommitFile(stage,target);
            } finally {if(File.Exists(stage) && !Product.Reparse(stage))File.Delete(stage);}
        }
    }
}
