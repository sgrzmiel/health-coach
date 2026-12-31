# Native app conventions (SwiftUI, iOS 17 + macOS 14)

Thin client of the FastAPI backend (`app/`). Web (`web/`) and native apps are developed together: a feature lands in the backend and both clients in one change.
The repo is public: only synthetic data in code, fixtures and screenshots.

## Layout and file ownership
```
apple/HealthCoach/                 synchronized folder: new files are picked up, never edit project.pbxproj for them
  App/        session, navigation shell          foundation
  Core/       models, API client (Foundation only, no macros)   foundation
  Demo/       demo data source and fixtures       foundation
  UI/         shared components                   foundation
  Features/Login/                                 done
  Features/<Name>/                                one owner per feature folder
```
Feature folders: `Today` (also Sleep and Movement), `Training`, `Health` (BP, labs, trends, doctor report),
`Coach` (chat, meals), `Goals`, `Form` (performance, journal, weekly report), `Settings` (also memory).
- Edit only your feature folder. Need something in Core/UI? Ask its owner; a small private helper in your folder is fine meanwhile.
- All files share one module and are copied flat: file names and type names must be unique. Prefix feature types (`TrainingWeekCard`), use `private` for helpers.
- Keep the root view names (`TodayView`, `TrainingView`, `HealthView`, `CoachView`, `GoalsView`, `FormView`, `SettingsView`).

## Add a screen
The shell owns the `NavigationStack`: never add one (except inside a `.sheet`). Push sub-screens with `NavigationLink`.
A link to another section uses `SectionLink(.training) { ... }`: it switches tab (or sidebar row) instead of pushing a root view.
Meals are added and edited only with `MealEditor` (`UI/MealEditor.swift`).
```swift
struct WeightScreen: View {
    @EnvironmentObject private var session: AppSession
    @StateObject private var action = ActionRunner()
    @State private var days = 90

    var body: some View {
        Screen(tr("Waga", "Weight")) {
            AsyncContent(id: days, load: { try await $0.weight(days: days) }) { data, reload in
                Card(tr("Trend", "Trend")) {
                    TrendChart(points: data.points.map { DatedValue(date: $0.date, value: $0.trend_kg) })
                }
                Button(tr("Dodaj 80 kg", "Add 80 kg")) {
                    action.run { try await session.api.addWeight(date: Day.today, kg: 80) } then: { reload() }
                }
                .disabled(action.busy)
            }
        }
        .actionAlert(action)
    }
}
```
Components: `Screen`, `Card(title, action:)`, `Metric`, `MetricGrid`, `Badge`, `TrendChart`, `AsyncContent`, `ActionRunner` + `.actionAlert`,
`EmptyStateView`, `ErrorStateView`, `LoadingView`, `LanguagePicker`, `Theme`, `.decimalInput()`, `.urlInput()`,
colours `Tone.color`, `Verdict.color/icon/word`, `Band.color`, `Mode.name`.

## API
`session.api` is an `APIClient` (real server or demo, same calls); method list in `Core/APIClient.swift`.
Errors are `APIError` with a ready `localizedDescription`. 401 is handled centrally: do nothing special.
After a change that affects other screens call `session.reloadData()`.

Model properties are the JSON keys (snake_case), 1:1 with `web/src/api.ts`. Optional = unknown: show a dash, never zero.
Dates are `"YYYY-MM-DD"` strings (`Day.date`, `Day.today`, `Fmt.shortDate`). Numbers go through `Fmt`; typed input through `Fmt.parse`.
String enums decode unrecognised values as `.unknown`.

## Localization
Both languages inline: `tr("Dziś", "Today")`; plurals `plural(n, pl: (one, few, many), en: (one, other))` with `{n}`.
No string tables. Call `tr` at render time (computed properties, not stored `static let`), so switching language works.
Server texts arrive already translated (`X-Lang` header).

## Demo mode
Launch argument `-demo` (disabled by default in the scheme) or the button on the login screen.
On macOS pass `-demo` alone: AppKit reads an unpaired argument (the `pl` in `-demo -lang pl`) as a file to open and shows no window.
`DemoDataSource` serves `Demo/fixtures/demo_<name>_<pl|en>.json`, shifting dates so the generation day is today.
It remembers goals, AI provider, push switch, journal and meals; other writes succeed but change nothing.
Parameters such as `days` are ignored; one exercise (`bench_press`) has history and a guide whatever key you ask for.
Fixtures were dumped from the real backend over a temporary database with synthetic data; regenerate them the same way, never from `health.db`.

## Platforms and checks
Isolate differences with `#if os(iOS)` / `#if os(macOS)`. System fonts, grouped cards, light and dark, Swift Charts, no alarm-red.
Build both before handing over (use your own `-derivedDataPath` when others build in parallel):
```sh
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
cd apple
xcodebuild -project HealthCoach.xcodeproj -scheme HealthCoach -destination 'platform=macOS' -derivedDataPath /tmp/dd-<name> build
xcodebuild -project HealthCoach.xcodeproj -scheme HealthCoach -destination 'generic/platform=iOS Simulator' -derivedDataPath /tmp/dd-<name> build
```
