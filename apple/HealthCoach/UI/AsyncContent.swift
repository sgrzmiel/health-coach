import SwiftUI

/// Loads a value and shows loading, error or content. Old data stays visible while reloading.
/// Reloads when `id` changes, after `reload()`, and on app-wide refresh.
///
///     AsyncContent(id: days, load: { try await $0.weight(days: days) }) { data, reload in ... }
struct AsyncContent<Value, Content: View>: View {
    @EnvironmentObject private var session: AppSession
    @State private var value: Value?
    @State private var error: String?
    @State private var attempt = 0

    private let id: AnyHashable
    private let load: (APIClient) async throws -> Value
    private let content: (Value, @escaping () -> Void) -> Content

    init(id: AnyHashable = 0,
         load: @escaping (APIClient) async throws -> Value,
         @ViewBuilder content: @escaping (_ value: Value, _ reload: @escaping () -> Void) -> Content) {
        self.id = id
        self.load = load
        self.content = content
    }

    var body: some View {
        VStack(spacing: Theme.spacing) {
            if let value {
                if let error { ErrorStateView(message: error, retry: reload) }
                content(value, reload)
            } else if let error {
                ErrorStateView(message: error, retry: reload)
            } else {
                LoadingView()
            }
        }
        .task(id: LoadKey(id: id, attempt: attempt, version: session.dataVersion)) { await run() }
    }

    private func reload() { attempt += 1 }

    @MainActor private func run() async {
        do {
            let loaded = try await load(session.api)
            guard !Task.isCancelled else { return }
            value = loaded
            error = nil
        } catch is CancellationError {
        } catch {
            if !Task.isCancelled { self.error = error.localizedDescription }
        }
    }
}

private struct LoadKey: Hashable {
    let id: AnyHashable
    let attempt: Int
    let version: Int
}

/// Runs a write (save, delete, sync) with a busy flag and an error alert.
///
///     @StateObject private var action = ActionRunner()
///     Button("Zapisz") { action.run { try await session.api.addWeight(date: d, kg: kg) } then: { reload() } }
///         .disabled(action.busy)
///     ... .actionAlert(action)
@MainActor
final class ActionRunner: ObservableObject {
    @Published private(set) var busy = false
    @Published var error: String?

    func run(_ work: @escaping () async throws -> Void, then: @escaping () -> Void = {}) {
        guard !busy else { return }
        busy = true
        error = nil
        Task {
            defer { busy = false }
            do {
                try await work()
                then()
            } catch is CancellationError {
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}

extension View {
    func actionAlert(_ runner: ActionRunner) -> some View {
        alert(tr("Nie udało się", "Something went wrong"),
              isPresented: Binding(get: { runner.error != nil }, set: { if !$0 { runner.error = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(runner.error ?? "")
        }
    }
}
