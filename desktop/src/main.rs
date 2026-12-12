//! Historical lap-by-lap replay using the last lap as a simple prediction.

#![forbid(unsafe_code)]

use rune::tok::{self, type_};
use rune::{AppSpec, Cx, El, col, el, row, text};
use serde::Deserialize;
use std::{env, fs, path::Path};

#[derive(Debug, Deserialize)]
struct Lap {
    session_key: u64,
    driver_number: u32,
    lap_number: u32,
    lap_duration: Option<f64>,
}

struct State {
    laps: Vec<Lap>,
    index: usize,
    error: Option<String>,
}

impl State {
    /// Parse one driver's laps, rejecting inconsistent or ambiguous input.
    fn parse(input: &str, driver: u32) -> Result<Self, String> {
        let all: Vec<Lap> = serde_json::from_str(input).map_err(|e| e.to_string())?;
        let mut laps: Vec<Lap> = all
            .into_iter()
            .filter(|lap| lap.driver_number == driver)
            .collect();
        if laps.is_empty() {
            return Err(format!("No laps found for driver {driver}."));
        }
        laps.sort_by_key(|lap| lap.lap_number);
        let session = laps[0].session_key;
        if laps.iter().any(|lap| {
            lap.session_key != session
                || lap.lap_number == 0
                || lap
                    .lap_duration
                    .is_some_and(|duration| !duration.is_finite() || duration <= 0.0)
        }) || laps
            .windows(2)
            .any(|pair| pair[0].lap_number == pair[1].lap_number)
        {
            return Err("Laps contain mixed sessions, duplicates or invalid values.".into());
        }
        Ok(Self {
            laps,
            index: 0,
            error: None,
        })
    }

    /// Load the configured OpenF1 file or expose the failure in the interface.
    fn load() -> Self {
        let result = (|| {
            let path = env::var("PACELAB_LAPS")
                .unwrap_or_else(|_| "data/raw/session_11253/laps/driver_1.json".into());
            let driver: u32 = env::var("PACELAB_DRIVER")
                .unwrap_or_else(|_| "1".into())
                .parse()
                .map_err(|_| "PACELAB_DRIVER must be a driver number.".to_string())?;
            let input = fs::read_to_string(Path::new(&path))
                .map_err(|e| format!("Cannot read {path}: {e}"))?;
            Self::parse(&input, driver)
        })();
        result.unwrap_or_else(|error| Self {
            laps: Vec::new(),
            index: 0,
            error: Some(error),
        })
    }
}

/// Format an observed lap time without substituting a missing value.
fn duration(value: Option<f64>) -> String {
    value.map_or_else(|| "Unavailable".into(), |seconds| format!("{seconds:.3} s"))
}

/// Summarize up to three laps that precede the selected lap.
fn earlier_laps(state: &State) -> String {
    let rows: Vec<String> = state.laps[..state.index]
        .iter()
        .rev()
        .take(3)
        .map(|lap| format!("Lap {}: {}", lap.lap_number, duration(lap.lap_duration)))
        .collect();
    if rows.is_empty() {
        "No earlier laps".into()
    } else {
        rows.join("    /    ")
    }
}

/// Present only the selected lap and the last-lap baseline.
fn view(state: &State, _: &mut Cx<State>) -> El {
    let theme = tok::theme(true);
    let mut screen = col()
        .w_full()
        .h_full()
        .padding(32.0)
        .gap(20.0)
        .fill(theme.bg)
        .child(text("PaceLab").font(type_::TITLE).color(theme.text))
        .child(
            text("Historical race replay")
                .font(type_::BODY)
                .color(theme.text_secondary),
        );

    if let Some(error) = &state.error {
        return screen
            .child(
                text("Unable to load laps")
                    .font(type_::TITLE)
                    .color(theme.text),
            )
            .child(text(error.clone()).font(type_::BODY).color(theme.text))
            .child(
                text("Check PACELAB_LAPS and PACELAB_DRIVER, then restart.")
                    .font(type_::BODY)
                    .color(theme.text_secondary),
            );
    }

    let lap = &state.laps[state.index];
    let info = format!(
        "Session {}   /   Driver {}   /   Lap {}",
        lap.session_key, lap.driver_number, lap.lap_number
    );
    let prediction = duration(lap.lap_duration);
    let previous_disabled = state.index == 0;
    let next_disabled = state.index + 1 == state.laps.len();
    let previous = el()
        .key("previous")
        .role("button")
        .label("Previous lap")
        .focusable(true)
        .disabled(previous_disabled)
        .padding(12.0)
        .fill(theme.control_off)
        .child(
            text("Previous lap")
                .font(type_::BODY)
                .color(if previous_disabled {
                    theme.text_secondary
                } else {
                    theme.text
                }),
        );
    let previous = if previous_disabled {
        previous
    } else {
        previous.on_press(|s: &mut State| s.index -= 1)
    };
    let next = el()
        .key("next")
        .role("button")
        .label("Next lap")
        .focusable(true)
        .disabled(next_disabled)
        .padding(12.0)
        .fill(theme.control_off)
        .child(text("Next lap").font(type_::BODY).color(if next_disabled {
            theme.text_secondary
        } else {
            theme.text
        }));
    let next = if next_disabled {
        next
    } else {
        next.on_press(|s: &mut State| s.index += 1)
    };
    screen = screen
        .child(text(info).font(type_::BODY).color(theme.text))
        .child(col().w_full().padding(20.0).gap(12.0).fill(theme.card)
            .child(text("Last completed lap").font(type_::BODY).color(theme.text_secondary))
            .child(text(duration(lap.lap_duration)).font(type_::TITLE).color(theme.text))
            .child(text("Next-lap baseline, if racing continues").font(type_::BODY).color(theme.text_secondary))
            .child(text(prediction).font(type_::TITLE).color(theme.text)))
        .child(text("Earlier laps").font(type_::BODY).color(theme.text_secondary))
        .child(text(earlier_laps(state)).font(type_::BODY).color(theme.text))
        .child(text("Baseline = last lap time. It assumes normal conditions; pit stops and race incidents can invalidate it.")
            .font(type_::BODY).color(theme.text_secondary))
        .child(row().gap(12.0).child(previous).child(next));
    screen
}

/// Start the native application.
fn main() {
    rune::run(AppSpec::new("PaceLab", (800.0, 600.0), State::load, view));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    /// Sort laps while retaining missing lap times.
    fn sorts_laps_and_keeps_missing_times() {
        let data = r#"[{"session_key":1,"driver_number":7,"lap_number":2,"lap_duration":null},
                       {"session_key":1,"driver_number":7,"lap_number":1,"lap_duration":90.1}]"#;
        let state = State::parse(data, 7).unwrap();
        assert_eq!(state.laps[0].lap_number, 1);
        assert_eq!(earlier_laps(&state), "No earlier laps");
        assert_eq!(duration(state.laps[1].lap_duration), "Unavailable");
    }

    #[test]
    /// Reject duplicate laps and mixed sessions for the selected driver.
    fn rejects_ambiguous_laps() {
        let duplicate = r#"[{"session_key":1,"driver_number":7,"lap_number":1},
                            {"session_key":1,"driver_number":7,"lap_number":1}]"#;
        let mixed = r#"[{"session_key":1,"driver_number":7,"lap_number":1},
                        {"session_key":2,"driver_number":7,"lap_number":2}]"#;
        assert!(State::parse(duplicate, 7).is_err());
        assert!(State::parse(mixed, 7).is_err());
        assert!(State::parse("[]", 7).is_err());
    }

    #[test]
    /// Advance and rewind without exposing laps beyond the selected one.
    fn replay_controls_and_history_follow_selected_lap() {
        use rune::{Env, Runtime};

        let data = r#"[{"session_key":1,"driver_number":7,"lap_number":1,"lap_duration":90.1},
                       {"session_key":1,"driver_number":7,"lap_number":2,"lap_duration":91.2}]"#;
        let state = State::parse(data, 7).unwrap();
        let env = Env {
            system_dark: true,
            scale: 1.0,
        };
        let mut runtime = Runtime::new(state, view, (800.0, 600.0), env);
        runtime.frame(0.0);
        let (x, y) = runtime.find("next").unwrap();
        runtime.pointer_down(x, y);
        runtime.pointer_up(x, y);
        runtime.frame(0.0);
        assert_eq!(runtime.state.index, 1);
        assert_eq!(earlier_laps(&runtime.state), "Lap 1: 90.100 s");
        let (x, y) = runtime.find("previous").unwrap();
        runtime.pointer_down(x, y);
        runtime.pointer_up(x, y);
        runtime.frame(0.0);
        assert_eq!(runtime.state.index, 0);
    }
}
