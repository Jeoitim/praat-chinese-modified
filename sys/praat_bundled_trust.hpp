// jeoitim: per-invocation verification for the modified edition's menu scripts.
#pragma once
#include "praat_chinese.h"
#include <filesystem>
#include <fstream>
#include <string>
#if defined (_WIN32)
    #include <windows.h>
    #include <wincrypt.h>
#elif defined (macintosh)
    #include <CommonCrypto/CommonDigest.h>
#elif ! defined (NO_GRAPHICS)
    #include <glib.h>
#endif

namespace bundledMenu {
    struct BundledFile {
        const char *path;
        const char *digest;
        bool usesPython;
    };
    #include "praat_bundled_hashes.inc"

    static bool matches (const void *bytes, size_t size, const char *expected) {
        if (size > 1024 * 1024)
            return false;
        unsigned char digest [32] {};
        #if defined (_WIN32)
            HCRYPTPROV provider = 0;
            HCRYPTHASH hash = 0;
            DWORD length = sizeof digest;
            if (! CryptAcquireContextW (& provider, nullptr, nullptr, PROV_RSA_AES, CRYPT_VERIFYCONTEXT))
                return false;
            const bool ok = CryptCreateHash (provider, CALG_SHA_256, 0, 0, & hash) &&
                CryptHashData (hash, static_cast<const BYTE *> (bytes), DWORD (size), 0) &&
                CryptGetHashParam (hash, HP_HASHVAL, digest, & length, 0) && length == sizeof digest;
            if (hash)
                CryptDestroyHash (hash);
            CryptReleaseContext (provider, 0);
            if (! ok)
                return false;
        #elif defined (macintosh)
            if (! CC_SHA256 (bytes, CC_LONG (size), digest))
                return false;
        #elif ! defined (NO_GRAPHICS)
            char *hex = g_compute_checksum_for_data (G_CHECKSUM_SHA256, static_cast<const guchar *> (bytes), size);
            const bool ok = hex && strcmp (hex, expected) == 0;
            g_free (hex);
            return ok;
        #else
            return false;
        #endif
        const char *digits = "0123456789abcdef";
        for (unsigned char value : digest)
            if (*expected ++ != digits [value >> 4] || *expected ++ != digits [value & 15])
                return false;
        return true;
    }

    static bool verified (MelderFile file, conststring32 text) {
        namespace fs = std::filesystem;
        try {
            const fs::path root = fs::path (praat_chineseDirectory ()) / "assets";
            const fs::path relative = fs::path (MelderFile_peekPath (file)).lexically_relative (root);
            for (const auto &entry : scripts) {
                if (relative != entry.path)
                    continue;
                if (! matches (text, Melder_length (text) * sizeof (char32), entry.digest))
                    return false;
                if (entry.usesPython) {
                    for (const auto &helper : helpers) {
                        std::ifstream stream (root / helper.path, std::ios::binary | std::ios::ate);
                        if (! stream || stream.tellg () <= 0 || stream.tellg () > 1024 * 1024)
                            return false;
                        std::string bytes (size_t (stream.tellg ()), '\0');
                        stream.seekg (0);
                        if (! stream.read (bytes.data (), bytes.size ()) ||
                                ! matches (bytes.data (), bytes.size (), helper.digest))
                            return false;
                    }
                }
                return true;
            }
        } catch (const std::exception &) {
            return false;
        }
        return false;
    }

    // UiForm retains this marker, never the trust decision itself.
    static char menuInvocation;
}
