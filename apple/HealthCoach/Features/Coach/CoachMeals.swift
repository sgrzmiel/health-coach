import SwiftUI

/// Today's meals: totals, add, edit, delete and favorites.
struct CoachMealsScreen: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    @State private var editing: Meal?
    @State private var adding = false

    var body: some View {
        Screen(tr("Dzisiejsze posiłki", "Today's meals")) {
            AsyncContent(load: { try await $0.meals(date: Day.today) }) { day, _ in
                Card(tr("Razem", "Total")) {
                    MetricGrid {
                        Metric(label: tr("Kalorie", "Calories"), value: Fmt.int(day.total.kcal), unit: "kcal")
                        Metric(label: tr("Białko", "Protein"), value: Fmt.int(day.total.protein_g), unit: "g")
                        Metric(label: tr("Węgle", "Carbs"), value: Fmt.int(day.total.carbs_g), unit: "g")
                        Metric(label: tr("Tłuszcz", "Fat"), value: Fmt.int(day.total.fat_g), unit: "g")
                    }
                }
                Card(tr("Posiłki", "Meals")) {
                    if day.meals.isEmpty {
                        EmptyStateView(icon: "fork.knife", text: tr("Nic jeszcze nie zapisano.", "Nothing logged yet."))
                    }
                    ForEach(day.meals) { meal in
                        Button { editing = meal } label: {
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(meal.name)
                                    Text([meal.time, "\(tr("B", "P")) \(Fmt.dec(meal.protein_g)) g"].compactMap { $0 }.joined(separator: " · "))
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer(minLength: 8)
                                Text("\(Fmt.int(meal.kcal)) kcal").monospacedDigit().foregroundStyle(.secondary)
                                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.tertiary)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .contextMenu {
                            Button(tr("Popraw", "Edit")) { editing = meal }
                            Button(tr("Usuń posiłek", "Delete meal"), role: .destructive) {
                                action.run { try await session.api.deleteMeal(id: meal.id) } then: { session.reloadData() }
                            }
                        }
                        if meal.id != day.meals.last?.id { Divider() }
                    }
                }
            }
            AsyncContent(load: { try await $0.favorites() }) { favorites, _ in
                if !favorites.isEmpty {
                    Card(tr("Ulubione", "Favorites")) {
                        ForEach(favorites) { favorite in
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(favorite.name)
                                    Text("\(Fmt.int(favorite.kcal)) kcal · \(tr("B", "P")) \(Fmt.dec(favorite.protein_g)) g")
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer(minLength: 8)
                                Button {
                                    let draft = favorite.mealDraft(date: Day.today, time: MealClock.string(Date()))
                                    action.run { try await session.api.addMeal(draft) } then: { session.reloadData() }
                                } label: {
                                    Image(systemName: "plus.circle.fill").font(.title2)
                                }
                                .buttonStyle(.plain)
                                .foregroundStyle(.tint)
                                .disabled(action.busy)
                                .accessibilityLabel(tr("Dodaj", "Add") + " " + favorite.name)
                            }
                        }
                    }
                }
            }
        }
        .toolbar {
            Button { adding = true } label: { Label(tr("Dodaj posiłek", "Add meal"), systemImage: "plus") }
        }
        .sheet(isPresented: $adding) { MealEditor(meal: nil) }
        .sheet(item: $editing) { meal in MealEditor(meal: meal) }
        .actionAlert(action)
    }
}
