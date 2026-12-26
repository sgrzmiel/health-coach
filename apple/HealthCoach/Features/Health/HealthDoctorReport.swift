import PDFKit
import SwiftUI
import WebKit

/// The server's print-ready report: shown as is, printable, shared as a paginated PDF.
struct HealthDoctorReportScreen: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var report = HealthReportModel()

    var body: some View {
        Group {
            if let error = report.error {
                ErrorStateView(message: error) { Task { await report.load(session.api) } }.padding()
            } else {
                ZStack {
                    HealthWebView(webView: report.webView)
                    if !report.ready { LoadingView().frame(maxHeight: .infinity).background(Theme.background) }
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .navigationTitle(tr("Raport dla lekarza", "Doctor report"))
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                if let file = report.pdfFile {
                    ShareLink(item: file) { Label(tr("Udostępnij PDF", "Share PDF"), systemImage: "square.and.arrow.up") }
                }
                Button {
                    report.printReport()
                } label: {
                    Label(tr("Drukuj", "Print"), systemImage: "printer")
                }
                .disabled(!report.ready)
            }
        }
        .task(id: session.language) { await report.load(session.api) }
        .onDisappear { report.discardFile() }
        .onAppear { report.restoreFile() }
    }
}

@MainActor
private final class HealthReportModel: NSObject, ObservableObject, WKNavigationDelegate {
    @Published private(set) var ready = false
    @Published private(set) var pdfFile: URL?
    @Published private(set) var error: String?

    let webView: WKWebView = {
        let config = WKWebViewConfiguration()
        config.defaultWebpagePreferences.allowsContentJavaScript = false
        config.websiteDataStore = .nonPersistent()
        return WKWebView(frame: CGRect(x: 0, y: 0, width: 800, height: 1100), configuration: config)
    }()

    private var pdfData: Data?
    private var name: String { tr("Raport dla lekarza", "Doctor report") + " \(Day.today)" }
    #if os(macOS)
    private var onSaved: ((Bool) -> Void)?
    #endif

    override init() {
        super.init()
        webView.navigationDelegate = self
    }

    func load(_ api: APIClient) async {
        ready = false
        error = nil
        discardFile()
        pdfData = nil
        do {
            let data = try await api.doctorReportHTML()
            // The page's own bar (back link, print button) does nothing here.
            let html = String(decoding: data, as: UTF8.self)
                .replacingOccurrences(of: "</head>", with: "<style>nav { display: none !important; }</style></head>")
            webView.loadHTMLString(html, baseURL: nil)
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ready = true
        // Give layout a moment before paginating.
        Task {
            try? await Task.sleep(nanoseconds: 400_000_000)
            makePDF()
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        self.error = error.localizedDescription
    }

    /// Only the report itself; links never leave the screen.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        decisionHandler(action.navigationType == .other ? .allow : .cancel)
    }

    func discardFile() {
        HealthTempFile.remove(pdfFile)
        pdfFile = nil
    }

    func restoreFile() {
        guard pdfFile == nil, let pdfData else { return }
        pdfFile = HealthTempFile.write(pdfData, name: name, ext: "pdf")
    }

    private func finish(_ data: Data) {
        pdfData = data
        pdfFile = HealthTempFile.write(data, name: name, ext: "pdf")
    }

    #if os(iOS)
    private func makePDF() {
        let renderer = UIPrintPageRenderer()
        renderer.addPrintFormatter(webView.viewPrintFormatter(), startingAtPageAt: 0)
        let paper = CGRect(x: 0, y: 0, width: 595.2, height: 841.8) // A4
        renderer.setValue(paper, forKey: "paperRect")
        renderer.setValue(paper.insetBy(dx: 28, dy: 28), forKey: "printableRect")
        let data = UIGraphicsPDFRenderer(bounds: paper).pdfData { context in
            for page in 0..<renderer.numberOfPages {
                context.beginPage()
                renderer.drawPage(at: page, in: context.pdfContextBounds)
            }
        }
        finish(data)
    }

    func printReport() {
        let controller = UIPrintInteractionController.shared
        let info = UIPrintInfo(dictionary: nil)
        info.jobName = name
        info.outputType = .general
        controller.printInfo = info
        controller.printFormatter = webView.viewPrintFormatter()
        controller.present(animated: true)
    }
    #else
    private func operation(_ info: NSPrintInfo) -> NSPrintOperation {
        info.paperSize = NSSize(width: 595.2, height: 841.8)
        info.topMargin = 34
        info.bottomMargin = 40
        info.leftMargin = 36
        info.rightMargin = 36
        info.horizontalPagination = .fit
        info.verticalPagination = .automatic
        info.isVerticallyCentered = false
        let op = webView.printOperation(with: info)
        op.view?.frame = webView.bounds
        return op
    }

    private func makePDF() {
        guard let window = webView.window, let url = HealthTempFile.url(name: name, ext: "pdf") else { return }
        let info = NSPrintInfo()
        info.jobDisposition = .save
        info.dictionary()[NSPrintInfo.AttributeKey.jobSavingURL] = url
        let op = operation(info)
        op.showsPrintPanel = false
        op.showsProgressPanel = false
        onSaved = { [weak self] ok in
            guard let self, ok, let data = try? Data(contentsOf: url) else { return }
            self.finish(data)
        }
        op.runModal(for: window, delegate: self, didRun: #selector(printDidRun(_:success:contextInfo:)), contextInfo: nil)
    }

    @objc private func printDidRun(_ op: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        onSaved?(success)
        onSaved = nil
    }

    func printReport() {
        guard let window = webView.window else { return }
        let op = operation(NSPrintInfo.shared.copy() as? NSPrintInfo ?? NSPrintInfo())
        op.jobTitle = name
        op.runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
    }
    #endif
}

#if os(iOS)
private struct HealthWebView: UIViewRepresentable {
    let webView: WKWebView
    func makeUIView(context: Context) -> WKWebView { webView }
    func updateUIView(_ view: WKWebView, context: Context) {}
}
#else
private struct HealthWebView: NSViewRepresentable {
    let webView: WKWebView
    func makeNSView(context: Context) -> WKWebView { webView }
    func updateNSView(_ view: WKWebView, context: Context) {}
}
#endif

/// Printing of a PDF document (lab documents).
@MainActor
enum HealthPrinter {
    static func print(pdf: PDFDocument, name: String) {
        #if os(iOS)
        let controller = UIPrintInteractionController.shared
        let info = UIPrintInfo(dictionary: nil)
        info.jobName = name
        controller.printInfo = info
        controller.printingItem = pdf.dataRepresentation()
        controller.present(animated: true)
        #else
        guard let window = NSApp.keyWindow,
              let op = pdf.printOperation(for: NSPrintInfo.shared, scalingMode: .pageScaleDownToFit, autoRotate: true) else { return }
        op.runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
        #endif
    }
}
