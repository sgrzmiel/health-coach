import SwiftUI

/// Stored workout assessments. A new one is asked for only by pressing the button.
struct WorkoutReviewsCard: View {
    let days: Int
    @EnvironmentObject private var session: AppSession

    var body: some View {
        AsyncContent(id: days, load: { try await $0.reviews(days: days) }) { reviews, reload in
            if !reviews.isEmpty {
                WorkoutReviewsList(reviews: reviews, reload: reload)
            }
        }
    }
}

private struct WorkoutReviewsList: View {
    let reviews: [WorkoutReview]
    let reload: () -> Void
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    @State private var asking: String?

    var body: some View {
        Card(tr("Ocena trenera", "Coach's assessment")) {
            ForEach(reviews) { review in
                VStack(alignment: .leading, spacing: 6) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(review.title).font(.body.weight(.medium))
                        Spacer(minLength: 4)
                        Text("\(Fmt.shortDate(review.date)) · \(Fmt.duration(minutes: review.minutes))")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    if let text = review.text {
                        Text(text).font(.callout).textSelection(.enabled)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Button(label(review)) {
                        let api = session.api
                        asking = review.key
                        action.run { _ = try await api.refreshReview(key: review.key) } then: { reload() }
                    }
                    .buttonStyle(.borderless)
                    .disabled(action.busy)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                if review.key != reviews.last?.key { Divider() }
            }
        }
        .actionAlert(action)
    }

    private func label(_ review: WorkoutReview) -> String {
        if action.busy && asking == review.key { return tr("Oceniam…", "Assessing…") }
        return review.text == nil ? tr("Oceń", "Assess") : tr("Oceń ponownie", "Assess again")
    }
}
