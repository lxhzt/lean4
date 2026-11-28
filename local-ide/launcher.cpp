// Native launcher with a persistent cache for the embedded GUI frontend.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <string>
#include <vector>
#include <cstdint>
#include <cstring>
#include <sstream>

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
    MessageBoxW(nullptr, message, L"大学数学证明验证器", MB_OK | MB_ICONERROR);
    return 1;
}

static std::wstring get_env(const wchar_t* name) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (!n) return L"";
    std::vector<wchar_t> value(n);
    DWORD written = GetEnvironmentVariableW(name, value.data(), n);
    if (!written || written >= n) return L"";
    return std::wstring(value.data(), written);
}

static bool make_dirs(const std::wstring& path) {
    int rc = SHCreateDirectoryExW(nullptr, path.c_str(), nullptr);
    if (rc == ERROR_SUCCESS || rc == ERROR_ALREADY_EXISTS || rc == ERROR_FILE_EXISTS)
        return true;
    DWORD attr = GetFileAttributesW(path.c_str());
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY);
}

static bool test_writable(const std::wstring& path) {
    std::wstring probe = path + L"\\.lean-ide-write-" + std::to_wstring(GetCurrentProcessId());
    HANDLE file = CreateFileW(probe.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                              FILE_ATTRIBUTE_TEMPORARY, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    CloseHandle(file);
    DeleteFileW(probe.c_str());
    return true;
}

static std::wstring choose_data_root(const std::wstring& executable) {
    std::wstring override = get_env(L"LEAN_IDE_HOME");
    if (!override.empty()) {
        if (make_dirs(override) && test_writable(override)) return override;
        return L"";
    }

    size_t slash = executable.find_last_of(L"\\/");
    std::wstring app_dir = slash == std::wstring::npos ? L"." : executable.substr(0, slash);
    std::wstring portable = app_dir + L"\\LocalLeanIDE-data";
    if (make_dirs(portable) && test_writable(portable)) return portable;

    std::wstring local = get_env(L"LOCALAPPDATA");
    if (!local.empty()) {
        std::wstring fallback = local + L"\\UniversityProofChecker\\LocalLeanIDE-v3";
        if (make_dirs(fallback) && test_writable(fallback)) return fallback;
    }
    return L"";
}

static bool write_frontend(HANDLE input, const Footer& footer,
                           const std::wstring& destination) {
    std::wstring temporary = destination + L".tmp-" + std::to_wstring(GetCurrentProcessId());
    HANDLE output = CreateFileW(temporary.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                                FILE_ATTRIBUTE_NORMAL, nullptr);
    if (output == INVALID_HANDLE_VALUE) return false;

    LARGE_INTEGER position{};
    position.QuadPart = static_cast<LONGLONG>(footer.offset);
    bool ok = SetFilePointerEx(input, position, nullptr, FILE_BEGIN);
    std::vector<char> buffer(1024 * 1024);
    uint64_t remaining = footer.length;
    while (ok && remaining) {
        DWORD count = static_cast<DWORD>(remaining < buffer.size() ? remaining : buffer.size());
        DWORD got = 0, wrote = 0;
        ok = ReadFile(input, buffer.data(), count, &got, nullptr) && got == count
          && WriteFile(output, buffer.data(), count, &wrote, nullptr) && wrote == count;
        if (ok) remaining -= count;
    }
    if (ok) ok = FlushFileBuffers(output) != 0;
    CloseHandle(output);
    if (!ok) {
        DeleteFileW(temporary.c_str());
        return false;
    }
    if (!MoveFileExW(temporary.c_str(), destination.c_str(),
                     MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(temporary.c_str());
        return false;
    }
    return true;
}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    std::vector<wchar_t> path(32768);
    DWORD n = GetModuleFileNameW(nullptr, path.data(), static_cast<DWORD>(path.size()));
    if (!n || n >= path.size()) return fail(L"Cannot locate application.");

    HANDLE input = CreateFileW(path.data(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                               OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (input == INVALID_HANDLE_VALUE) return fail(L"Cannot read application.");

    LARGE_INTEGER size{}, position{};
    BY_HANDLE_FILE_INFORMATION info{};
    Footer footer{};
    DWORD got = 0;
    bool valid = GetFileSizeEx(input, &size) && GetFileInformationByHandle(input, &info)
              && size.QuadPart >= static_cast<LONGLONG>(sizeof(Footer));
    position.QuadPart = -static_cast<LONGLONG>(sizeof(Footer));
    valid = valid && SetFilePointerEx(input, position, nullptr, FILE_END)
        && ReadFile(input, &footer, sizeof(footer), &got, nullptr) && got == sizeof(footer)
        && !memcmp(footer.magic, "LEANV3!!", 8)
        && footer.offset < static_cast<uint64_t>(size.QuadPart)
        && footer.length > 0
        && footer.length <= static_cast<uint64_t>(size.QuadPart) - footer.offset - sizeof(Footer);
    if (!valid) {
        CloseHandle(input);
        return fail(L"应用程序文件不完整或版本标记无效。请重新下载完整的 v3 构建附件。");
    }

    std::wstring data_root = choose_data_root(path.data());
    if (data_root.empty()) {
        CloseHandle(input);
        return fail(L"无法创建持久化数据目录。请设置 LEAN_IDE_HOME 为一个有写入权限且空间充足的文件夹。");
    }
    if (!SetEnvironmentVariableW(L"LEAN_IDE_HOME", data_root.c_str())) {
        CloseHandle(input);
        return fail(L"Cannot configure persistent data directory.");
    }

    // PyInstaller's small one-file bootstrap also uses TEMP. Keep it on the
    // same selected drive; LEAN_IDE_TEMP is the explicit override.
    std::wstring temp_dir = get_env(L"LEAN_IDE_TEMP");
    if (temp_dir.empty()) temp_dir = data_root + L"\\temp";
    if (!make_dirs(temp_dir)) {
        CloseHandle(input);
        return fail(L"Cannot create the application temporary directory.");
    }
    if (!SetEnvironmentVariableW(L"TEMP", temp_dir.c_str()) ||
        !SetEnvironmentVariableW(L"TMP", temp_dir.c_str())) {
        CloseHandle(input);
        return fail(L"Cannot configure the application temporary directory.");
    }

    std::wostringstream stamp;
    stamp << size.QuadPart << L"-" << info.ftLastWriteTime.dwHighDateTime
          << L"-" << info.ftLastWriteTime.dwLowDateTime
          << L"-" << footer.offset << L"-" << footer.length;
    std::wstring cache_dir = data_root + L"\\launcher\\" + stamp.str();
    if (!make_dirs(cache_dir)) {
        CloseHandle(input);
        return fail(L"Cannot create the persistent GUI cache directory.");
    }
    std::wstring frontend = cache_dir + L"\\frontend.exe";
    bool cached = false;
    WIN32_FILE_ATTRIBUTE_DATA cached_info{};
    if (GetFileAttributesExW(frontend.c_str(), GetFileExInfoStandard, &cached_info)) {
        ULARGE_INTEGER cached_size{};
        cached_size.HighPart = cached_info.nFileSizeHigh;
        cached_size.LowPart = cached_info.nFileSizeLow;
        cached = cached_size.QuadPart == footer.length;
    }
    if (!cached && !write_frontend(input, footer, frontend)) {
        CloseHandle(input);
        return fail(L"无法释放内置图形界面程序到持久化缓存目录。");
    }
    CloseHandle(input);

    std::wstring cmd = quote(frontend) + L" --payload " + quote(path.data());
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (argv) {
        for (int i = 1; i < argc; ++i) cmd += L" " + quote(argv[i]);
        LocalFree(argv);
    }

    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    std::vector<wchar_t> mutable_cmd(cmd.begin(), cmd.end());
    mutable_cmd.push_back(0);
    DWORD code = 1;
    if (CreateProcessW(frontend.c_str(), mutable_cmd.data(), nullptr, nullptr, FALSE, 0,
                       nullptr, nullptr, &si, &pi)) {
        CloseHandle(pi.hThread);
        WaitForSingleObject(pi.hProcess, INFINITE);
        GetExitCodeProcess(pi.hProcess, &code);
        CloseHandle(pi.hProcess);
    } else {
        fail(L"无法启动内置图形界面程序。");
    }
    // Deliberately keep frontend.exe and the installed Lean/Mathlib runtime.
    return static_cast<int>(code);
}
