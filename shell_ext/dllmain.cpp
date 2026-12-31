#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlwapi.h>
#include <shobjidl_core.h>
#include <strsafe.h>
#include <atomic>
#include <string>
#include <vector>
#include <algorithm>
#include <cwctype>

#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "shell32.lib")

// {7E9B4C12-5D3A-4F8B-A123-9C4E8D2F1A01}
static const CLSID CLSID_QuickConvertRoot = {
    0x7e9b4c12, 0x5d3a, 0x4f8b, {0xa1, 0x23, 0x9c, 0x4e, 0x8d, 0x2f, 0x1a, 0x01}
};

static HINSTANCE g_hInst = nullptr;
static std::atomic<long> g_cDllRef{0};

static bool IsWin11ClassicMenuForced() {
    HKEY hKey = nullptr;
    LONG res = RegOpenKeyExW(
        HKEY_CURRENT_USER,
        L"Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\\InprocServer32",
        0,
        KEY_READ,
        &hKey
    );
    if (res == ERROR_SUCCESS && hKey != nullptr) {
        RegCloseKey(hKey);
        return true;
    }
    return false;
}

static std::wstring GetModuleDirectory() {
    wchar_t buf[MAX_PATH] = {};
    DWORD len = GetModuleFileNameW(g_hInst, buf, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) return L"";
    PathRemoveFileSpecW(buf);
    return std::wstring(buf);
}

static std::wstring GetInstallRootDir() {
    std::wstring dir = GetModuleDirectory();
    // If DLL lives inside <install_dir>\shell_ext, go up one folder
    std::wstring lower = dir;
    std::transform(lower.begin(), lower.end(), lower.begin(), ::towlower);
    const std::wstring suffix = L"\\shell_ext";
    if (lower.size() > suffix.size() &&
        lower.compare(lower.size() - suffix.size(), suffix.size(), suffix) == 0) {
        dir.resize(dir.size() - suffix.size());
    }
    return dir;
}

static std::wstring ResolveIniPath() {
    wchar_t appdata[MAX_PATH] = {};
    DWORD n = GetEnvironmentVariableW(L"APPDATA", appdata, MAX_PATH);
    if (n > 0 && n < MAX_PATH) {
        std::wstring p = std::wstring(appdata) + L"\\QuickConvert\\menu_rules.ini";
        if (GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES) {
            return p;
        }
    }
    std::wstring fallback = GetInstallRootDir() + L"\\menu_rules.ini";
    return fallback;
}

static std::wstring ReadIniStr(const std::wstring& iniPath, const wchar_t* section, const wchar_t* key, const wchar_t* defVal = L"") {
    wchar_t buf[1024] = {};
    GetPrivateProfileStringW(section, key, defVal, buf, _countof(buf), iniPath.c_str());
    return std::wstring(buf);
}

static int ReadIniInt(const std::wstring& iniPath, const wchar_t* section, const wchar_t* key, int defVal = 0) {
    return static_cast<int>(GetPrivateProfileIntW(section, key, defVal, iniPath.c_str()));
}

static std::wstring GetFirstSelectedExtension(IShellItemArray* psiItemArray) {
    if (!psiItemArray) return L"";
    DWORD count = 0;
    if (FAILED(psiItemArray->GetCount(&count)) || count == 0) return L"";

    IShellItem* item = nullptr;
    if (FAILED(psiItemArray->GetItemAt(0, &item)) || !item) return L"";

    SFGAOF attrs = 0;
    bool isFolder = SUCCEEDED(item->GetAttributes(SFGAO_FOLDER, &attrs)) && (attrs & SFGAO_FOLDER);
    if (isFolder) {
        item->Release();
        return L"";
    }

    PWSTR pszPath = nullptr;
    std::wstring ext;
    if (SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH, &pszPath)) && pszPath) {
        const wchar_t* dot = PathFindExtensionW(pszPath);
        if (dot && *dot == L'.') {
            ext = dot;
            std::transform(ext.begin(), ext.end(), ext.begin(), ::towlower);
        }
        CoTaskMemFree(pszPath);
    }
    item->Release();
    return ext;
}

static void LaunchConvertCommand(const std::wstring& targetId, IShellItemArray* psiItemArray) {
    if (!psiItemArray || targetId.empty()) return;

    std::wstring iniPath = ResolveIniPath();
    std::wstring exePath = ReadIniStr(iniPath, L"Global", L"ExePath", L"");
    if (exePath.empty() || GetFileAttributesW(exePath.c_str()) == INVALID_FILE_ATTRIBUTES) {
        exePath = GetInstallRootDir() + L"\\QuickConvert.exe";
    }

    DWORD count = 0;
    if (FAILED(psiItemArray->GetCount(&count)) || count == 0) return;

    std::wstring cmdLine = L"\"" + exePath + L"\" --convert --target " + targetId;
    int added = 0;
    for (DWORD i = 0; i < count; ++i) {
        IShellItem* item = nullptr;
        if (SUCCEEDED(psiItemArray->GetItemAt(i, &item)) && item) {
            PWSTR pszPath = nullptr;
            if (SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH, &pszPath)) && pszPath) {
                cmdLine += L" \"";
                cmdLine += pszPath;
                cmdLine += L"\"";
                added++;
                CoTaskMemFree(pszPath);
            }
            item->Release();
        }
    }
    if (added == 0) return;

    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};

    std::vector<wchar_t> mutableCmd(cmdLine.begin(), cmdLine.end());
    mutableCmd.push_back(L'\0');

    std::wstring workDir = GetInstallRootDir();
    if (CreateProcessW(
            exePath.c_str(),
            mutableCmd.data(),
            nullptr,
            nullptr,
            FALSE,
            CREATE_NO_WINDOW,
            nullptr,
            workDir.empty() ? nullptr : workDir.c_str(),
            &si,
            &pi)) {
        CloseHandle(pi.hProcess);
        CloseHandle(pi.hThread);
    }
}

// ---------------------------------------------------------------------------
// Separator IExplorerCommand
// ---------------------------------------------------------------------------
class SeparatorCommand final : public IExplorerCommand {
    std::atomic<long> m_ref{1};
public:
    SeparatorCommand() { g_cDllRef++; }
    ~SeparatorCommand() { g_cDllRef--; }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IExplorerCommand) {
            *ppv = static_cast<IExplorerCommand*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() override { return ++m_ref; }
    IFACEMETHODIMP_(ULONG) Release() override {
        long r = --m_ref;
        if (r == 0) delete this;
        return r;
    }

    IFACEMETHODIMP GetTitle(IShellItemArray*, PWSTR* ppszName) override {
        *ppszName = nullptr;
        return S_FALSE;
    }
    IFACEMETHODIMP GetIcon(IShellItemArray*, PWSTR* ppszIcon) override {
        *ppszIcon = nullptr;
        return E_NOTIMPL;
    }
    IFACEMETHODIMP GetToolTip(IShellItemArray*, PWSTR* ppszInfotip) override {
        *ppszInfotip = nullptr;
        return E_NOTIMPL;
    }
    IFACEMETHODIMP GetCanonicalName(GUID* pguidCommandName) override {
        *pguidCommandName = GUID_NULL;
        return E_NOTIMPL;
    }
    IFACEMETHODIMP GetState(IShellItemArray*, BOOL, EXPCMDSTATE* pCmdState) override {
        *pCmdState = ECS_ENABLED;
        return S_OK;
    }
    IFACEMETHODIMP Invoke(IShellItemArray*, IBindCtx*) override { return S_OK; }
    IFACEMETHODIMP GetFlags(EXPCMDFLAGS* pFlags) override {
        *pFlags = ECF_ISSEPARATOR;
        return S_OK;
    }
    IFACEMETHODIMP EnumSubCommands(IEnumExplorerCommand** ppEnum) override {
        *ppEnum = nullptr;
        return E_NOTIMPL;
    }
};

// ---------------------------------------------------------------------------
// Leaf Subcommand IExplorerCommand
// ---------------------------------------------------------------------------
class SubConvertCommand final : public IExplorerCommand {
    std::atomic<long> m_ref{1};
    std::wstring m_targetId;
    std::wstring m_label;
    std::wstring m_iconPath;
public:
    SubConvertCommand(std::wstring targetId, std::wstring label, std::wstring iconPath)
        : m_targetId(std::move(targetId)), m_label(std::move(label)), m_iconPath(std::move(iconPath)) {
        g_cDllRef++;
    }
    ~SubConvertCommand() { g_cDllRef--; }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IExplorerCommand) {
            *ppv = static_cast<IExplorerCommand*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() override { return ++m_ref; }
    IFACEMETHODIMP_(ULONG) Release() override {
        long r = --m_ref;
        if (r == 0) delete this;
        return r;
    }

    IFACEMETHODIMP GetTitle(IShellItemArray*, PWSTR* ppszName) override {
        return SHStrDupW(m_label.c_str(), ppszName);
    }
    IFACEMETHODIMP GetIcon(IShellItemArray*, PWSTR* ppszIcon) override {
        if (m_iconPath.empty()) {
            *ppszIcon = nullptr;
            return E_NOTIMPL;
        }
        return SHStrDupW(m_iconPath.c_str(), ppszIcon);
    }
    IFACEMETHODIMP GetToolTip(IShellItemArray*, PWSTR* ppszInfotip) override {
        *ppszInfotip = nullptr;
        return E_NOTIMPL;
    }
    IFACEMETHODIMP GetCanonicalName(GUID* pguidCommandName) override {
        *pguidCommandName = GUID_NULL;
        return E_NOTIMPL;
    }
    IFACEMETHODIMP GetState(IShellItemArray*, BOOL, EXPCMDSTATE* pCmdState) override {
        *pCmdState = ECS_ENABLED;
        return S_OK;
    }
    IFACEMETHODIMP Invoke(IShellItemArray* psiItemArray, IBindCtx*) override {
        LaunchConvertCommand(m_targetId, psiItemArray);
        return S_OK;
    }
    IFACEMETHODIMP GetFlags(EXPCMDFLAGS* pFlags) override {
        *pFlags = ECF_DEFAULT;
        return S_OK;
    }
    IFACEMETHODIMP EnumSubCommands(IEnumExplorerCommand** ppEnum) override {
        *ppEnum = nullptr;
        return E_NOTIMPL;
    }
};

// ---------------------------------------------------------------------------
// Subcommand Enumerator
// ---------------------------------------------------------------------------
class SubCommandEnum final : public IEnumExplorerCommand {
    std::atomic<long> m_ref{1};
    std::vector<IExplorerCommand*> m_items;
    size_t m_index{0};
public:
    explicit SubCommandEnum(std::vector<IExplorerCommand*> items) : m_items(std::move(items)) {
        g_cDllRef++;
    }
    ~SubCommandEnum() {
        for (auto* cmd : m_items) {
            if (cmd) cmd->Release();
        }
        g_cDllRef--;
    }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IEnumExplorerCommand) {
            *ppv = static_cast<IEnumExplorerCommand*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() override { return ++m_ref; }
    IFACEMETHODIMP_(ULONG) Release() override {
        long r = --m_ref;
        if (r == 0) delete this;
        return r;
    }

    IFACEMETHODIMP Next(ULONG celt, IExplorerCommand** pUICommand, ULONG* pceltFetched) override {
        ULONG fetched = 0;
        while (fetched < celt && m_index < m_items.size()) {
            pUICommand[fetched] = m_items[m_index];
            pUICommand[fetched]->AddRef();
            fetched++;
            m_index++;
        }
        if (pceltFetched) *pceltFetched = fetched;
        return (fetched == celt) ? S_OK : S_FALSE;
    }
    IFACEMETHODIMP Skip(ULONG celt) override {
        m_index = (std::min)(m_items.size(), m_index + static_cast<size_t>(celt));
        return (m_index < m_items.size()) ? S_OK : S_FALSE;
    }
    IFACEMETHODIMP Reset() override {
        m_index = 0;
        return S_OK;
    }
    IFACEMETHODIMP Clone(IEnumExplorerCommand** ppenum) override {
        *ppenum = nullptr;
        return E_NOTIMPL;
    }
};

// ---------------------------------------------------------------------------
// Root Flyout Command (Shown on Win11 Modern Top-Level Menu)
// ---------------------------------------------------------------------------
class QuickConvertRootCommand final : public IExplorerCommand {
    std::atomic<long> m_ref{1};
    std::wstring m_cachedExt;
public:
    QuickConvertRootCommand() { g_cDllRef++; }
    ~QuickConvertRootCommand() { g_cDllRef--; }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IExplorerCommand) {
            *ppv = static_cast<IExplorerCommand*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() override { return ++m_ref; }
    IFACEMETHODIMP_(ULONG) Release() override {
        long r = --m_ref;
        if (r == 0) delete this;
        return r;
    }

    IFACEMETHODIMP GetTitle(IShellItemArray*, PWSTR* ppszName) override {
        std::wstring iniPath = ResolveIniPath();
        std::wstring title = ReadIniStr(iniPath, L"Global", L"RootTitle", L"\x5FEB\x901F\x8F49\x6A94");
        return SHStrDupW(title.c_str(), ppszName);
    }

    IFACEMETHODIMP GetIcon(IShellItemArray*, PWSTR* ppszIcon) override {
        std::wstring iniPath = ResolveIniPath();
        std::wstring iconPath = ReadIniStr(iniPath, L"Global", L"IconPath", L"");
        if (iconPath.empty()) {
            iconPath = GetInstallRootDir() + L"\\assets\\app_icon.ico";
        }
        std::wstring spec = iconPath + L",0";
        return SHStrDupW(spec.c_str(), ppszIcon);
    }

    IFACEMETHODIMP GetToolTip(IShellItemArray*, PWSTR* ppszInfotip) override {
        *ppszInfotip = nullptr;
        return E_NOTIMPL;
    }

    IFACEMETHODIMP GetCanonicalName(GUID* pguidCommandName) override {
        *pguidCommandName = CLSID_QuickConvertRoot;
        return S_OK;
    }

    IFACEMETHODIMP GetState(IShellItemArray* psiItemArray, BOOL, EXPCMDSTATE* pCmdState) override {
        *pCmdState = ECS_HIDDEN;
        // Avoid duplicate entries when user enabled Windows 11 classic right-click menu
        if (IsWin11ClassicMenuForced()) {
            return S_OK;
        }
        std::wstring ext = GetFirstSelectedExtension(psiItemArray);
        if (ext.empty()) {
            return S_OK;
        }
        std::wstring iniPath = ResolveIniPath();
        int cnt = ReadIniInt(iniPath, ext.c_str(), L"Count", 0);
        if (cnt > 0) {
            m_cachedExt = ext;
            *pCmdState = ECS_ENABLED;
        }
        return S_OK;
    }

    IFACEMETHODIMP Invoke(IShellItemArray*, IBindCtx*) override { return S_OK; }

    IFACEMETHODIMP GetFlags(EXPCMDFLAGS* pFlags) override {
        *pFlags = ECF_HASSUBCOMMANDS;
        return S_OK;
    }

    IFACEMETHODIMP EnumSubCommands(IEnumExplorerCommand** ppEnum) override {
        *ppEnum = nullptr;
        if (m_cachedExt.empty()) return E_FAIL;

        std::wstring iniPath = ResolveIniPath();
        std::wstring iconPath = ReadIniStr(iniPath, L"Global", L"IconPath", L"");
        if (iconPath.empty()) {
            iconPath = GetInstallRootDir() + L"\\assets\\app_icon.ico";
        }
        std::wstring iconSpec = iconPath + L",0";

        int cnt = ReadIniInt(iniPath, m_cachedExt.c_str(), L"Count", 0);
        std::vector<IExplorerCommand*> items;
        items.reserve(static_cast<size_t>(cnt) * 2);

        for (int i = 0; i < cnt; ++i) {
            wchar_t keyId[64], keyLabel[64], keySep[64];
            StringCchPrintfW(keyId, _countof(keyId), L"Item%d_Id", i);
            StringCchPrintfW(keyLabel, _countof(keyLabel), L"Item%d_Label", i);
            StringCchPrintfW(keySep, _countof(keySep), L"Item%d_Sep", i);

            std::wstring tid = ReadIniStr(iniPath, m_cachedExt.c_str(), keyId);
            std::wstring label = ReadIniStr(iniPath, m_cachedExt.c_str(), keyLabel);
            int sep = ReadIniInt(iniPath, m_cachedExt.c_str(), keySep, 0);

            if (tid.empty() || label.empty()) continue;
            if (sep == 1 && !items.empty()) {
                items.push_back(new SeparatorCommand());
            }
            items.push_back(new SubConvertCommand(tid, label, iconSpec));
        }

        if (items.empty()) return E_FAIL;
        *ppEnum = new SubCommandEnum(std::move(items));
        return S_OK;
    }
};

// ---------------------------------------------------------------------------
// COM Class Factory & DLL Exports
// ---------------------------------------------------------------------------
class QuickConvertClassFactory final : public IClassFactory {
    std::atomic<long> m_ref{1};
public:
    QuickConvertClassFactory() { g_cDllRef++; }
    ~QuickConvertClassFactory() { g_cDllRef--; }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() override { return ++m_ref; }
    IFACEMETHODIMP_(ULONG) Release() override {
        long r = --m_ref;
        if (r == 0) delete this;
        return r;
    }

    IFACEMETHODIMP CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (pUnkOuter != nullptr) return CLASS_E_NOAGGREGATION;
        auto* cmd = new QuickConvertRootCommand();
        HRESULT hr = cmd->QueryInterface(riid, ppv);
        cmd->Release();
        return hr;
    }
    IFACEMETHODIMP LockServer(BOOL fLock) override {
        if (fLock) g_cDllRef++;
        else g_cDllRef--;
        return S_OK;
    }
};

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID) {
    if (ul_reason_for_call == DLL_PROCESS_ATTACH) {
        g_hInst = hModule;
        DisableThreadLibraryCalls(hModule);
    }
    return TRUE;
}

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (rclsid != CLSID_QuickConvertRoot) return CLASS_E_CLASSNOTAVAILABLE;
    auto* factory = new QuickConvertClassFactory();
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
}

STDAPI DllCanUnloadNow() {
    return (g_cDllRef.load() == 0) ? S_OK : S_FALSE;
}
