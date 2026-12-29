import Cocoa
import WebKit

final class DragBarView: NSView {
    override var mouseDownCanMoveWindow: Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? {
        return super.hitTest(point)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var loadingView: NSView!
    private var loadingLabel: NSTextField!
    private var backendProcess: Process?
    private var backendLogHandle: FileHandle?
    private var spawnedByUs = false
    private var isTerminating = false
    private let host = "127.0.0.1"
    private let port = 8765
    private var baseURL: URL { URL(string: "http://\(host):\(port)/?desktop=1")! }
    private var healthURL: URL { URL(string: "http://\(host):\(port)/api/meta")! }
    private var activeDownloadDest: URL?

    func applicationDidFinishLaunching(_ notification: Notification) {
        setupMainMenu()
        setupWindow()
        ensureBackendAndLoad()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag {
            window.makeKeyAndOrderFront(nil)
        }
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        isTerminating = true
        stopSpawnedBackend()
    }

    private func setupMainMenu() {
        let mainMenu = NSMenu()

        // App 菜单
        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu(title: "App 拆解库")
        appMenu.addItem(withTitle: "关于 App 拆解库", action: #selector(showAbout), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "重启本地服务", action: #selector(restartBackendAction), keyEquivalent: "R")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "隐藏 App 拆解库", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let hideOthers = appMenu.addItem(withTitle: "隐藏其他", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        hideOthers.keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(withTitle: "全部显示", action: #selector(NSApplication.unhideAllApplications(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "退出 App 拆解库", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu

        // 编辑菜单（确保 WKWebView 内输入框支持 Cmd+C/V/A/Z）
        let editMenuItem = NSMenuItem()
        mainMenu.addItem(editMenuItem)
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu

        // 视图菜单
        let viewMenuItem = NSMenuItem()
        mainMenu.addItem(viewMenuItem)
        let viewMenu = NSMenu(title: "视图")
        viewMenu.addItem(withTitle: "刷新页面", action: #selector(reloadPage), keyEquivalent: "r")
        viewMenu.addItem(withTitle: "快速搜索文案 / App", action: #selector(openSearchPalette), keyEquivalent: "k")
        viewMenu.addItem(NSMenuItem.separator())
        viewMenu.addItem(withTitle: "在浏览器中打开 Web 版", action: #selector(openInBrowser), keyEquivalent: "o")
        viewMenu.addItem(NSMenuItem.separator())
        let fullScreen = viewMenu.addItem(withTitle: "进入全屏", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        fullScreen.keyEquivalentModifierMask = [.command, .control]
        viewMenuItem.submenu = viewMenu

        // 窗口菜单
        let winMenuItem = NSMenuItem()
        mainMenu.addItem(winMenuItem)
        let winMenu = NSMenu(title: "窗口")
        winMenu.addItem(withTitle: "最小化", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        winMenu.addItem(withTitle: "缩放", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        winMenu.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        winMenuItem.submenu = winMenu

        NSApp.mainMenu = mainMenu
        NSApp.windowsMenu = winMenu
    }

    private func setupWindow() {
        let rect = NSRect(x: 0, y: 0, width: 1440, height: 920)
        window = NSWindow(
            contentRect: rect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
            backing: .buffered,
            defer: false
        )
        window.title = "App 拆解库"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.minSize = NSSize(width: 1080, height: 700)
        window.isMovableByWindowBackground = false
        window.center()
        window.setFrameAutosaveName("AppResearchMainWindow")

        let contentView = NSView(frame: rect)
        contentView.autoresizingMask = [.width, .height]
        window.contentView = contentView

        let config = WKWebViewConfiguration()
        config.preferences.setValue(true, forKey: "developerExtrasEnabled")
        config.applicationNameForUserAgent = "AppResearchDesktop/1.0"

        webView = WKWebView(frame: contentView.bounds, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        contentView.addSubview(webView)

        // 顶部 34px 原生拖动条（避开左上角红黄绿窗口按钮区）
        let dragBar = DragBarView(frame: NSRect(x: 78, y: contentView.bounds.height - 34, width: contentView.bounds.width - 78, height: 34))
        dragBar.autoresizingMask = [.width, .minYMargin]
        contentView.addSubview(dragBar)

        // 原生启动加载占位视图
        loadingView = NSView(frame: contentView.bounds)
        loadingView.autoresizingMask = [.width, .height]
        loadingView.wantsLayer = true
        loadingView.layer?.backgroundColor = NSColor.windowBackgroundColor.cgColor

        let spinner = NSProgressIndicator()
        spinner.style = .spinning
        spinner.controlSize = .regular
        spinner.translatesAutoresizingMaskIntoConstraints = false
        spinner.startAnimation(nil)

        loadingLabel = NSTextField(labelWithString: "正在启动 App 拆解库本地引擎…")
        loadingLabel.font = NSFont.systemFont(ofSize: 14, weight: .medium)
        loadingLabel.textColor = NSColor.secondaryLabelColor
        loadingLabel.translatesAutoresizingMaskIntoConstraints = false

        loadingView.addSubview(spinner)
        loadingView.addSubview(loadingLabel)
        NSLayoutConstraint.activate([
            spinner.centerXAnchor.constraint(equalTo: loadingView.centerXAnchor),
            spinner.centerYAnchor.constraint(equalTo: loadingView.centerYAnchor, constant: -16),
            loadingLabel.centerXAnchor.constraint(equalTo: loadingView.centerXAnchor),
            loadingLabel.topAnchor.constraint(equalTo: spinner.bottomAnchor, constant: 12),
        ])
        contentView.addSubview(loadingView)

        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func isBackendAlive(completion: @escaping (Bool) -> Void) {
        var req = URLRequest(url: healthURL)
        req.timeoutInterval = 0.8
        let task = URLSession.shared.dataTask(with: req) { _, resp, err in
            let ok = (err == nil) && ((resp as? HTTPURLResponse)?.statusCode == 200)
            DispatchQueue.main.async { completion(ok) }
        }
        task.resume()
    }

    private func ensureBackendAndLoad() {
        isBackendAlive { [weak self] alive in
            guard let self = self else { return }
            if alive {
                self.loadAppURL()
            } else {
                self.startBackendProcess()
                self.waitForBackend(attempts: 60)
            }
        }
    }

    private func resolveAppRuntime() -> (workDir: String, pythonPath: String, dataDir: String?) {
        let fm = FileManager.default
        let env = ProcessInfo.processInfo.environment

        // 1. 优先同步本地开发仓库，确保 Web 与桌面 App 功能/数据 100% 实时同步
        let home = NSHomeDirectory()
        let repoCandidates = [
            env["APPR_REPO_DIR"],
            (home as NSString).appendingPathComponent("Workspace/repos/app-research"),
        ].compactMap { $0 }

        for dir in repoCandidates {
            let entry = (dir as NSString).appendingPathComponent("appr.py")
            if fm.fileExists(atPath: entry) {
                let venvPy = (dir as NSString).appendingPathComponent(".venv/bin/python")
                let py = fm.isExecutableFile(atPath: venvPy) ? venvPy : "/usr/bin/python3"
                return (dir, py, env["APPR_DATA_DIR"])
            }
        }

        // 2. 独立安装包模式：运行 .app/Contents/Resources/app/ 内的打包版本
        let resApp = ((Bundle.main.resourcePath ?? "") as NSString).appendingPathComponent("app")
        let appSupport = (home as NSString).appendingPathComponent("Library/Application Support/App拆解库")
        let dataDir = env["APPR_DATA_DIR"] ?? (appSupport as NSString).appendingPathComponent("data")
        try? fm.createDirectory(atPath: dataDir, withIntermediateDirectories: true)
        let bundledVenvPy = (appSupport as NSString).appendingPathComponent(".venv/bin/python")
        let py = fm.isExecutableFile(atPath: bundledVenvPy) ? bundledVenvPy : "/usr/bin/python3"
        return (resApp, py, dataDir)
    }

    private func openBackendLogHandle(workDir: String, dataDir: String?) -> FileHandle {
        let fm = FileManager.default
        let logDir = dataDir ?? (workDir as NSString).appendingPathComponent("data")
        try? fm.createDirectory(atPath: logDir, withIntermediateDirectories: true)
        let logPath = (logDir as NSString).appendingPathComponent("desktop_server.log")
        if !fm.fileExists(atPath: logPath) {
            fm.createFile(atPath: logPath, contents: nil)
        }
        if let fh = FileHandle(forWritingAtPath: logPath) {
            fh.seekToEndOfFile()
            return fh
        }
        return FileHandle.nullDevice
    }

    private func startBackendProcess() {
        stopSpawnedBackend()
        let rt = resolveAppRuntime()
        let proc = Process()
        proc.currentDirectoryURL = URL(fileURLWithPath: rt.workDir)
        proc.executableURL = URL(fileURLWithPath: rt.pythonPath)
        proc.arguments = ["appr.py", "serve", "--host", host, "--port", "\(port)"]

        var env = ProcessInfo.processInfo.environment
        if let d = rt.dataDir, !d.isEmpty {
            env["APPR_DATA_DIR"] = d
        }
        let venvBin = (rt.workDir as NSString).appendingPathComponent(".venv/bin")
        let basePath = env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"
        env["PATH"] = "\(venvBin):/opt/homebrew/bin:/usr/local/bin:\(basePath)"
        let xcodeDev = "/Applications/Xcode.app/Contents/Developer"
        if (env["DEVELOPER_DIR"] ?? "").isEmpty && FileManager.default.fileExists(atPath: xcodeDev) {
            env["DEVELOPER_DIR"] = xcodeDev
        }
        env["PYTHONUNBUFFERED"] = "1"
        proc.environment = env

        let logHandle = openBackendLogHandle(workDir: rt.workDir, dataDir: rt.dataDir)
        backendLogHandle = logHandle
        proc.standardOutput = logHandle
        proc.standardError = logHandle
        proc.terminationHandler = { [weak self] p in
            DispatchQueue.main.async {
                guard let self = self, !self.isTerminating, self.spawnedByUs, self.backendProcess === p else { return }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
                    guard !self.isTerminating else { return }
                    self.isBackendAlive { alive in
                        if !alive && !self.isTerminating {
                            self.startBackendProcess()
                        }
                    }
                }
            }
        }
        do {
            try proc.run()
            backendProcess = proc
            spawnedByUs = true
        } catch {
            loadingLabel.stringValue = "本地服务启动失败：\(error.localizedDescription)"
        }
    }

    private func stopSpawnedBackend() {
        let oldProc = backendProcess
        let wasSpawned = spawnedByUs
        backendProcess = nil
        spawnedByUs = false
        if wasSpawned, let p = oldProc, p.isRunning {
            p.terminationHandler = nil
            p.terminate()
            p.waitUntilExit()
        }
        try? backendLogHandle?.close()
        backendLogHandle = nil
    }

    private func waitForBackend(attempts: Int) {
        if attempts <= 0 {
            loadingLabel.stringValue = "连接本地服务超时（127.0.0.1:\(port)），请按 ⌘⇧R 重试"
            return
        }
        isBackendAlive { [weak self] alive in
            guard let self = self else { return }
            if alive {
                self.loadAppURL()
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
                    self.waitForBackend(attempts: attempts - 1)
                }
            }
        }
    }

    private func loadAppURL() {
        let req = URLRequest(url: baseURL, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 15)
        webView.load(req)
    }

    // MARK: - 菜单响应
    @objc private func showAbout() {
        let alert = NSAlert()
        alert.messageText = "App 拆解库 · Desktop Studio"
        alert.informativeText = "本地自托管 App 拆解与变现调研桌面端。\n与 Web 版共享同一套本地引擎与数据目录，所有功能自动同步更新。"
        alert.addButton(withTitle: "好的")
        alert.runModal()
    }

    @objc private func reloadPage() {
        webView.reloadFromOrigin()
    }

    @objc private func openSearchPalette() {
        webView.evaluateJavaScript("window.__apprOpenCmdK && window.__apprOpenCmdK();", completionHandler: nil)
    }

    @objc private func openInBrowser() {
        if let url = URL(string: "http://\(host):\(port)/") {
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func restartBackendAction() {
        loadingView.isHidden = false
        loadingLabel.stringValue = "正在重启本地服务…"
        if spawnedByUs {
            startBackendProcess()
            waitForBackend(attempts: 60)
        } else {
            // 触发外部服务的热重启文件
            let rt = resolveAppRuntime()
            let dataDir = rt.dataDir ?? (rt.workDir as NSString).appendingPathComponent("data")
            let trig = (dataDir as NSString).appendingPathComponent(".reload_trigger")
            try? "\(Date().timeIntervalSince1970)\n".write(toFile: trig, atomically: true, encoding: .utf8)
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) { [weak self] in
                self?.waitForBackend(attempts: 40)
            }
        }
    }

    // MARK: - WKNavigationDelegate
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loadingView.isHidden = true
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if navigationAction.shouldPerformDownload {
            decisionHandler(.download)
            return
        }
        if let url = navigationAction.request.url, let scheme = url.scheme?.lowercased(),
           (scheme == "http" || scheme == "https"),
           url.host != "127.0.0.1" && url.host != "localhost" {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    // MARK: - WKDownloadDelegate
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let downloads = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory())
        var dest = downloads.appendingPathComponent(suggestedFilename)
        if FileManager.default.fileExists(atPath: dest.path) {
            let stem = dest.deletingPathExtension().lastPathComponent
            let ext = dest.pathExtension
            let ts = Int(Date().timeIntervalSince1970)
            dest = downloads.appendingPathComponent(ext.isEmpty ? "\(stem)_\(ts)" : "\(stem)_\(ts).\(ext)")
        }
        activeDownloadDest = dest
        completionHandler(dest)
    }

    func downloadDidFinish(_ download: WKDownload) {
        if let dest = activeDownloadDest {
            NSWorkspace.shared.activateFileViewerSelecting([dest])
            activeDownloadDest = nil
        }
    }

    // MARK: - WKUIDelegate (alert / confirm / prompt / file picker)
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url {
            if url.host == "127.0.0.1" || url.host == "localhost" {
                webView.load(navigationAction.request)
            } else {
                NSWorkspace.shared.open(url)
            }
        }
        return nil
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = "提示"
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.runModal()
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = "请确认"
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        let res = alert.runModal()
        completionHandler(res == .alertFirstButtonReturn)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let alert = NSAlert()
        alert.messageText = prompt
        let input = NSTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 24))
        input.stringValue = defaultText ?? ""
        alert.accessoryView = input
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        let res = alert.runModal()
        completionHandler(res == .alertFirstButtonReturn ? input.stringValue : nil)
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { resp in
            completionHandler(resp == .OK ? panel.urls : nil)
        }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
