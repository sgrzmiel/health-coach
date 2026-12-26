import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

struct CoachView: View {
    @EnvironmentObject private var session: AppSession
    @ObservedObject private var outbox = CoachOutbox.shared
    @State private var editing: Meal?
    @State private var pickedItem: PhotosPickerItem?
    @State private var showLibrary = false
    @State private var showCamera = false
    @State private var showFiles = false
    @State private var dropTargeted = false
    @FocusState private var focused: Bool

    private static let end = "coach-end"

    private var prompts: [String] {
        [tr("Co dziś trenować?", "What should I train today?"),
         tr("Ile mogę jeszcze zjeść?", "How much can I still eat?"),
         tr("Co na kolację z dużą ilością białka?", "A high-protein dinner idea?"),
         tr("Waga stoi — dlaczego?", "My weight is stuck. Why?")]
    }

    var body: some View {
        ScrollViewReader { proxy in
            Screen(AppSection.coach.title) {
                AsyncContent(load: { try await $0.chat().messages }) { messages, _ in
                    conversation(merged(messages), proxy: proxy)
                }
                Color.clear.frame(height: 1).id(Self.end)
            }
            .safeAreaInset(edge: .bottom) { composer }
            .onChange(of: outbox.pending) { scroll(proxy) }
            .onChange(of: outbox.sent.count) { scroll(proxy) }
        }
        .toolbar {
            NavigationLink {
                CoachMealsScreen()
            } label: {
                Label(tr("Dzisiejsze posiłki", "Today's meals"), systemImage: "fork.knife")
            }
        }
        .sheet(item: $editing) { meal in MealEditor(meal: meal) }
        .photosPicker(isPresented: $showLibrary, selection: $pickedItem, matching: .images)
        .onChange(of: pickedItem) { loadPicked() }
        .fileImporter(isPresented: $showFiles, allowedContentTypes: [.image]) { result in
            if case .success(let url) = result { load(url) }
        }
        .dropDestination(for: CoachDroppedImage.self) { items, _ in
            guard let first = items.first else { return false }
            attach(first.data)
            return true
        } isTargeted: { dropTargeted = $0 }
        .overlay {
            if dropTargeted {
                RoundedRectangle(cornerRadius: Theme.radius)
                    .strokeBorder(Color.accentColor, style: StrokeStyle(lineWidth: 2, dash: [8]))
                    .padding(8)
                    .allowsHitTesting(false)
            }
        }
        #if os(iOS)
        .fullScreenCover(isPresented: $showCamera) {
            CoachCamera { attach($0) }.ignoresSafeArea()
        }
        .scrollDismissesKeyboard(.interactively)
        #endif
        .onAppear { outbox.attach(session.api.source); outbox.activate(demo: session.isDemo) }
    }

    private func merged(_ loaded: [Message]) -> [Message] {
        let ids = Set(loaded.map(\.id))
        return loaded + outbox.sent.filter { !ids.contains($0.id) }
    }

    private func scroll(_ proxy: ScrollViewProxy) {
        DispatchQueue.main.async { withAnimation { proxy.scrollTo(Self.end, anchor: .bottom) } }
    }

    // MARK: Conversation

    @ViewBuilder private func conversation(_ messages: [Message], proxy: ScrollViewProxy) -> some View {
        VStack(spacing: 10) {
            if messages.isEmpty && outbox.pending == nil {
                Card {
                    Text(tr("Napisz, co zjadłeś, wyślij zdjęcie talerza albo zapytaj o trening.",
                            "Tell me what you ate, send a photo of your plate or ask about training."))
                        .font(.headline)
                    Text(tr("Liczby liczy aplikacja, ja je tłumaczę. Gdy czegoś nie wiem, powiem.",
                            "The app does the maths, I explain it. When I do not know something, I say so."))
                        .foregroundStyle(.secondary)
                }
            }
            ForEach(Array(messages.enumerated()), id: \.element.id) { index, message in
                let date = String(message.created_at.prefix(10))
                if index == 0 || String(messages[index - 1].created_at.prefix(10)) != date {
                    Text(Fmt.shortDate(date)).font(.caption).foregroundStyle(.secondary)
                }
                CoachBubble(mine: message.role == .user) {
                    if message.has_image {
                        Label(tr("Zdjęcie", "Photo"), systemImage: "camera").font(.caption).foregroundStyle(.secondary)
                    }
                    if !message.text.isEmpty { CoachRichText(text: message.text) }
                }
                ForEach(message.meals) { meal in mealCard(meal) }
            }
            if let pending = outbox.pending {
                CoachBubble(mine: true) { Text(pending) }
                CoachBubble(mine: false) {
                    ProgressView().controlSize(.small).accessibilityLabel(tr("Coach pisze", "Coach is typing"))
                }
            }
        }
        .onAppear { DispatchQueue.main.async { proxy.scrollTo(Self.end, anchor: .bottom) } }
    }

    private func mealCard(_ meal: Meal) -> some View {
        Button { editing = meal } label: {
            HStack(spacing: 10) {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                VStack(alignment: .leading, spacing: 2) {
                    Text(meal.name).font(.subheadline.weight(.semibold))
                    Text("\(Fmt.int(meal.kcal)) kcal · \(tr("B", "P")) \(Fmt.int(meal.protein_g)) g"
                         + (meal.confidence == .low ? " · " + tr("szacunek", "estimate") : ""))
                        .font(.caption).foregroundStyle(.secondary)
                }
                Spacer(minLength: 8)
                Text(tr("Popraw", "Edit")).font(.caption).foregroundStyle(.tint)
            }
            .padding(12)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    // MARK: Composer

    private var canSend: Bool {
        outbox.pending == nil && (outbox.photo != nil || !outbox.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }

    private func send(_ text: String) {
        outbox.send(text, session: session)
    }

    private var composer: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let error = outbox.error {
                Text(error).font(.footnote).foregroundStyle(.orange)
            }
            if outbox.draft.isEmpty && outbox.photo == nil && outbox.pending == nil {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack {
                        ForEach(prompts, id: \.self) { prompt in
                            Button(prompt) { send(prompt) }.buttonStyle(.bordered).buttonBorderShape(.capsule)
                        }
                    }
                }
            }
            if let photo = outbox.photo {
                Image(decorative: photo.preview, scale: 1)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 84, height: 84)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    .overlay(alignment: .topTrailing) {
                        Button { outbox.photo = nil } label: {
                            Image(systemName: "xmark.circle.fill")
                                .symbolRenderingMode(.palette)
                                .foregroundStyle(.white, .black.opacity(0.6))
                                .font(.title3)
                        }
                        .buttonStyle(.plain)
                        .padding(4)
                        .accessibilityLabel(tr("Usuń zdjęcie", "Remove photo"))
                    }
                    .accessibilityLabel(tr("Załączone zdjęcie", "Attached photo"))
            }
            HStack(alignment: .bottom, spacing: 10) {
                photoButton
                TextField(tr("Napisz do coacha", "Message your coach"), text: $outbox.draft, axis: .vertical)
                    .textFieldStyle(.plain)
                    .lineLimit(1...6)
                    .focused($focused)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .background(Theme.fill, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                    .onKeyPress(keys: [.return]) { press in
                        guard !press.modifiers.contains(.shift) && !press.modifiers.contains(.option) else { return .ignored }
                        send(outbox.draft)
                        return .handled
                    }
                Button { send(outbox.draft) } label: {
                    Image(systemName: "arrow.up.circle.fill").font(.title)
                }
                .buttonStyle(.plain)
                .foregroundStyle(canSend ? Color.accentColor : Color.secondary)
                .disabled(!canSend)
                .accessibilityLabel(tr("Wyślij", "Send"))
            }
        }
        .frame(maxWidth: Theme.contentWidth)
        .padding(.horizontal)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity)
        .background(.bar)
    }

    @ViewBuilder private var photoButton: some View {
        #if os(iOS)
        Menu {
            if CoachCamera.isAvailable {
                Button { showCamera = true } label: { Label(tr("Aparat", "Camera"), systemImage: "camera") }
            }
            Button { showLibrary = true } label: { Label(tr("Biblioteka zdjęć", "Photo library"), systemImage: "photo") }
            Button { showFiles = true } label: { Label(tr("Pliki", "Files"), systemImage: "folder") }
        } label: {
            Image(systemName: "camera").font(.title2).frame(height: 34)
        }
        .accessibilityLabel(tr("Dodaj zdjęcie", "Add photo"))
        #else
        Button { showFiles = true } label: { Image(systemName: "photo").font(.title2).frame(height: 30) }
            .buttonStyle(.plain)
            .help(tr("Dodaj zdjęcie (możesz też przeciągnąć je na okno)", "Add a photo (you can also drag it onto the window)"))
            .accessibilityLabel(tr("Dodaj zdjęcie", "Add photo"))
        #endif
    }

    // MARK: Photos

    private func attach(_ data: Data) {
        if let photo = CoachPhoto(data: data) {
            outbox.photo = photo
            outbox.error = nil
        } else {
            photoFailed()
        }
    }

    private func photoFailed() {
        outbox.error = tr("Nie udało się odczytać tego zdjęcia.", "Could not read that photo.")
    }

    private func load(_ url: URL) {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        if let data = try? Data(contentsOf: url) { attach(data) } else { photoFailed() }
    }

    private func loadPicked() {
        guard let item = pickedItem else { return }
        pickedItem = nil
        Task {
            if let data = try? await item.loadTransferable(type: Data.self) { attach(data) } else { photoFailed() }
        }
    }
}

/// An image dragged in: either a file (Finder) or raw image data (Photos, a browser).
private struct CoachDroppedImage: Transferable {
    let data: Data

    static var transferRepresentation: some TransferRepresentation {
        FileRepresentation(importedContentType: .image) { CoachDroppedImage(data: try Data(contentsOf: $0.file)) }
        DataRepresentation(importedContentType: .image) { CoachDroppedImage(data: $0) }
    }
}

private struct CoachBubble<Content: View>: View {
    let mine: Bool
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 6) { content }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(mine ? Color.accentColor.opacity(0.16) : Theme.card,
                        in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            .textSelection(.enabled)
            .padding(mine ? .leading : .trailing, 36)
            .frame(maxWidth: .infinity, alignment: mine ? .trailing : .leading)
    }
}

/// Paragraphs, bullet lists and **bold** only: model output never becomes links or markup.
private struct CoachRichText: View {
    let text: String

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(text.components(separatedBy: "\n\n").enumerated()), id: \.offset) { _, block in
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(Array(block.components(separatedBy: "\n").enumerated()), id: \.offset) { _, line in
                        row(line)
                    }
                }
            }
        }
    }

    @ViewBuilder private func row(_ line: String) -> some View {
        if let marker = line.range(of: #"^\s*[-*•] "#, options: .regularExpression) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text("•")
                bold(String(line[marker.upperBound...]))
            }
        } else {
            bold(line.replacingOccurrences(of: #"^#+ "#, with: "", options: .regularExpression))
        }
    }

    private func bold(_ line: String) -> Text {
        let parts = line.components(separatedBy: "**")
        let balanced = parts.count % 2 == 1
        return parts.enumerated().reduce(Text("")) { result, part in
            let piece = Text(verbatim: part.element)
            return result + (balanced && part.offset % 2 == 1 ? piece.bold() : piece)
        }
    }
}
