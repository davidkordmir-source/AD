// This build-time helper accepts public resources only. No issuer material ships here.
using System;
using System.IO;

namespace Studio371 {
    internal static class ExportResources {
        static void Write(string path, byte[] icon, byte[] logo, byte[] key) {
            Product.LocalOnly(path);
            Product.WriteNew(path, Branding.Win32Resource(icon, Branding.Logo(logo), Branding.PublicOnly(key)));
        }

        public static int Main(string[] args) {
            try {
                Product.RequireHost();
                if (args.Length == 4 && args[0] == "launcher") {
                    byte[] icon = Product.ReadSmall(args[1], 4 * 1024 * 1024);
                    // LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE.
                    Write(args[2], icon, Branding.Resource(args[3], 101), Branding.Resource(args[3], 102));
                } else if (args.Length == 5 && args[0] == "launcher-logo") {
                    Product.Check(String.Equals(Path.GetExtension(args[4]),".png",StringComparison.OrdinalIgnoreCase),
                                  "A PNG is required.");
                    Write(args[2],Product.ReadSmall(args[1],4*1024*1024),
                          Product.ReadSmall(args[4],32*1024*1024),Branding.Resource(args[3],102));
                } else if (args.Length == 5 && args[0] == "public") {
                    Product.Check(String.Equals(Path.GetExtension(args[3]), ".png", StringComparison.OrdinalIgnoreCase)
                        && String.Equals(Path.GetFileName(args[4]), "public_key.json", StringComparison.OrdinalIgnoreCase),
                        "A PNG and the issuer's public_key.json are required.");
                    Write(args[2], Product.ReadSmall(args[1], 4 * 1024 * 1024),
                          Product.ReadSmall(args[3], 32 * 1024 * 1024), Product.ReadSmall(args[4], 8192));
                } else if (args.Length == 3 && args[0] == "verify") {
                    byte[] image = Branding.Resource(args[1], 101);
                    byte[] key = Branding.PublicOnly(Branding.Resource(args[1], 102));
                    byte[] icon = Product.ReadSmall(args[2], 4 * 1024 * 1024);
                    Product.Check(Product.Hash(Branding.Win32Resource(icon, image, key)) ==
                                  Product.Hash(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Launcher.res")),
                                  "Embedded public resources differ from the verified inputs.");
                } else {
                    throw new ArgumentException("Use tools/build.py setup with approved public inputs.");
                }
                return 0;
            } catch (Exception error) {
                Console.Error.WriteLine(error.Message);
                return 1;
            }
        }
    }
}
