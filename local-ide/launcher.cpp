// Small native launcher. Large ZIP64 payload is an overlay, not a PE section.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shellapi.h>
#include <string>
#include <vector>
#include <cstdint>
#include <cstring>

struct Footer { uint64_t offset, length; char magic[8]; };
static_assert(sizeof(Footer) == 24);
static std::wstring quote(const std::wstring& arg) {
    std::wstring r = L"\"";
    size_t slashes = 0;
    for (wchar_t c : arg) {
        if (c == L'\\') { ++slashes; continue; }
        if (c == L'"') { r.append(slashes * 2 + 1, L'\\'); r += c; }
        else { r.append(slashes, L'\\'); r += c; }
        slashes = 0;
    }
    r.append(slashes * 2, L'\\');
    return r + L"\"";
}
static int fail(const wchar_t* message) {
    MessageBoxW(nullptr, message, L"Local Lean IDE", MB_OK | MB_ICONERROR);
    return 1;
}
int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    std::vector<wchar_t> path(32768), tmp(32768), dir(32768);
    DWORD n = GetModuleFileNameW(nullptr, path.data(), (DWORD)path.size());
    if (!n || n == path.size()) return fail(L"Cannot locate application.");
    HANDLE input = CreateFileW(path.data(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                               OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (input == INVALID_HANDLE_VALUE) return fail(L"Cannot read application.");
    LARGE_INTEGER size{}, pos{};
    Footer footer{};
    DWORD got = 0;
    bool valid = GetFileSizeEx(input, &size) && size.QuadPart >= sizeof(Footer);
    pos.QuadPart = -static_cast<LONGLONG>(sizeof(Footer));
    valid = valid && SetFilePointerEx(input, pos, nullptr, FILE_END)
        && ReadFile(input, &footer, sizeof(footer), &got, nullptr) && got == sizeof(footer)
        && !memcmp(footer.magic, "LEANV2!!", 8)
        && footer.offset < (uint64_t)size.QuadPart
        && footer.length > 0 && footer.length <= (uint64_t)size.QuadPart - footer.offset - sizeof(Footer);
    if (!valid) { CloseHandle(input); return fail(L"Invalid or incomplete application bundle."); }
    DWORD t = GetTempPathW((DWORD)tmp.size(), tmp.data());
    if (!t || t >= tmp.size() || !GetTempFileNameW(tmp.data(), L"lci", 0, dir.data())) {
        CloseHandle(input); return fail(L"Cannot create temporary launcher directory.");
    }
    DeleteFileW(dir.data());
    if (!CreateDirectoryW(dir.data(), nullptr)) { CloseHandle(input); return fail(L"Cannot create temporary directory."); }
    std::wstring exe = std::wstring(dir.data()) + L"\\frontend.exe";
    HANDLE out = CreateFileW(exe.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    pos.QuadPart = footer.offset;
    bool ok = out != INVALID_HANDLE_VALUE && SetFilePointerEx(input, pos, nullptr, FILE_BEGIN);
    std::vector<char> buffer(1024*1024);
    uint64_t remaining = footer.length;
    while (ok && remaining) {
        DWORD count = (DWORD)(remaining < buffer.size() ? remaining : buffer.size()), wrote = 0;
        ok = ReadFile(input, buffer.data(), count, &got, nullptr) && got == count
            && WriteFile(out, buffer.data(), count, &wrote, nullptr) && wrote == count;
        if (ok) remaining -= count;
    }
    if (out != INVALID_HANDLE_VALUE) CloseHandle(out);
    CloseHandle(input);
    if (!ok) { DeleteFileW(exe.c_str()); RemoveDirectoryW(dir.data()); return fail(L"Cannot extract frontend."); }
    std::wstring cmd = quote(exe) + L" --payload " + quote(path.data());
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (argv) {
        for (int i=1; i<argc; ++i) cmd += L" " + quote(argv[i]);
        LocalFree(argv);
    }
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    std::vector<wchar_t> mutableCmd(cmd.begin(), cmd.end()); mutableCmd.push_back(0);
    DWORD code = 1;
    if (CreateProcessW(exe.c_str(), mutableCmd.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) {
        CloseHandle(pi.hThread);
        WaitForSingleObject(pi.hProcess, INFINITE);
        GetExitCodeProcess(pi.hProcess, &code);
        CloseHandle(pi.hProcess);
    } else { fail(L"Cannot start embedded frontend."); }
    DeleteFileW(exe.c_str()); RemoveDirectoryW(dir.data());
    return (int)code;
}
