import PDFKit
import SwiftUI

/// Imaging and descriptive results. Hidden when there are none.
struct HealthDocuments: View {
    var body: some View {
        AsyncContent(load: { try await $0.labDocuments() }) { docs, _ in
            if !docs.isEmpty {
                Card(tr("Badania obrazowe i opisowe", "Imaging and descriptive results")) {
                    ForEach(docs) { doc in
                        NavigationLink {
                            HealthDocumentScreen(document: doc)
                        } label: {
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(doc.name).fontWeight(.semibold).lineLimit(2)
                                    Text(doc.healthSubtitle).font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                            }
                            .multilineTextAlignment(.leading)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .padding(.vertical, 2)
                    }
                }
            }
        }
    }
}

private extension LabDocument {
    var healthSubtitle: String {
        [HealthLabText.date(date), lab].filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

private struct HealthDocumentScreen: View {
    let document: LabDocument

    var body: some View {
        Screen(document.name) {
            Card {
                Text(document.healthSubtitle).font(.caption).foregroundStyle(.secondary)
                if !document.conclusion.isEmpty {
                    Text(document.conclusion)
                        .textSelection(.enabled)
                        .padding(10)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Theme.fill, in: RoundedRectangle(cornerRadius: 10))
                }
                Text(document.description).textSelection(.enabled)
                if document.has_file {
                    NavigationLink {
                        HealthPdfScreen(document: document)
                    } label: {
                        Label(tr("Otwórz PDF", "Open PDF"), systemImage: "doc.richtext").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.large)
                }
                Text(tr("Tekst przepisany z PDF; w razie wątpliwości sprawdź oryginał.",
                        "Text copied from the PDF; check the original if in doubt."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

private struct HealthPdfScreen: View {
    let document: LabDocument

    @EnvironmentObject private var session: AppSession
    @State private var pdf: PDFDocument?
    @State private var file: URL?
    @State private var error: String?
    @State private var attempt = 0

    var body: some View {
        Group {
            if let pdf {
                HealthPdfView(document: pdf)
            } else if let error {
                ErrorStateView(message: error) { self.error = nil; attempt += 1 }.padding()
            } else {
                LoadingView()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .navigationTitle(document.name)
        .toolbar {
            if let file, let pdf {
                ToolbarItemGroup(placement: .primaryAction) {
                    ShareLink(item: file) { Label(tr("Udostępnij", "Share"), systemImage: "square.and.arrow.up") }
                    Button {
                        HealthPrinter.print(pdf: pdf, name: document.name)
                    } label: {
                        Label(tr("Drukuj", "Print"), systemImage: "printer")
                    }
                }
            }
        }
        .task(id: attempt) { await load() }
        .onDisappear { HealthTempFile.remove(file) }
        .onAppear { if let pdf, let file, let data = pdf.dataRepresentation() { try? data.write(to: file) } }
    }

    private func load() async {
        guard pdf == nil else { return }
        do {
            let data = try await session.api.labDocumentFile(id: document.id)
            guard let parsed = PDFDocument(data: data) else {
                error = tr("Nie udało się otworzyć pliku PDF.", "Could not open the PDF file.")
                return
            }
            file = HealthTempFile.write(data, name: "\(document.date) \(document.name)", ext: "pdf")
            pdf = parsed
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }
}

/// Short-lived copies used by the share sheet; removed when the screen closes.
enum HealthTempFile {
    static func url(name: String, ext: String) -> URL? {
        let safe = String(name.map { $0.isLetter || $0.isNumber || " -_".contains($0) ? $0 : "-" }.prefix(80))
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("health-share", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("\(safe).\(ext)")
    }
    static func write(_ data: Data, name: String, ext: String) -> URL? {
        guard let url = url(name: name, ext: ext), (try? data.write(to: url)) != nil else { return nil }
        return url
    }
    static func remove(_ url: URL?) {
        if let url { try? FileManager.default.removeItem(at: url) }
    }
}

#if os(iOS)
private struct HealthPdfView: UIViewRepresentable {
    let document: PDFDocument
    func makeUIView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.document = document
        return view
    }
    func updateUIView(_ view: PDFView, context: Context) {}
}
#else
private struct HealthPdfView: NSViewRepresentable {
    let document: PDFDocument
    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.document = document
        return view
    }
    func updateNSView(_ view: PDFView, context: Context) {}
}
#endif
