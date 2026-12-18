// NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
//! Moment-scoring engine. The Python shell feeds signals in and
//! reads ranked windows out; all the per-second math lives here
//! so a 3-hour VOD scores in milliseconds with no runtime deps.
//!
//! Input (stdin, one block per line):
//!   duration count min_len max_len mode
//!   energy: comma-separated dB per second
//!   cues:   comma-separated start:score keyword hits
//!   cuts:   comma-separated scene-cut seconds
//! Output: one "start end score" line per picked moment.

use std::io::Read;

fn median(values: &[f64]) -> f64 {
    if values.is_empty() {
        return 0.0;
    }
    let mut sorted = values.to_vec();
    sorted.sort_by(|a, b| a.partial_cmp(b).unwrap());
    sorted[sorted.len() / 2]
}

pub fn score_moments(
    duration: f64,
    energy: &[f64],
    cue_hits: &[(f64, f64)],
    cuts: &[f64],
    count: usize,
    min_len: f64,
    max_len: f64,
    mode: &str,
) -> Vec<(f64, f64, f64)> {
    if duration <= 0.0 {
        return Vec::new();
    }
    let (w_loud, w_word, w_scene) = match mode {
        "action" => (1.6, 0.5, 1.8),
        "dialogue" => (0.5, 1.8, 0.4),
        _ => (1.0, 1.0, 1.0),
    };
    let seconds = duration as usize;
    let mut score = vec![0.0f64; seconds + 1];

    for (i, &level) in energy.iter().take(seconds).enumerate() {
        let from = i.saturating_sub(120);
        let baseline = median(&energy[from..i.max(from + 1).min(energy.len())]);
        let jump = level - baseline;
        if jump > 4.0 {
            score[i] += (jump / 3.0).min(4.0) * w_loud;
        }
        if level > -12.0 {
            score[i] += 0.8;
        }
    }
    for &(at, value) in cue_hits {
        let idx = (at as usize).min(seconds);
        score[idx] += value * w_word;
    }
    for &cut in cuts {
        let idx = (cut as usize).min(seconds);
        score[idx] += 0.5 * w_scene;
    }

    let mut prefix = vec![0.0f64; score.len() + 1];
    for (i, v) in score.iter().enumerate() {
        prefix[i + 1] = prefix[i] + v;
    }
    let length = if duration <= max_len {
        duration
    } else {
        min_len.max(max_len.min(duration))
    };
    let mut windows: Vec<(f64, f64)> = Vec::new();
    let mut start = 0.0;
    while start + length <= duration + 0.5 {
        let lo = start as usize;
        let hi = ((start + length) as usize).min(seconds);
        windows.push((prefix[hi] - prefix[lo], start));
        start += 2.0;
    }
    windows.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap());

    let mut picked: Vec<(f64, f64, f64)> = Vec::new();
    for (value, start) in windows {
        let end = (start + length).min(duration);
        if picked.iter().any(|&(s, e, _)| start < e && end > s) {
            continue;
        }
        picked.push((start, end, (value * 100.0).round() / 100.0));
        if picked.len() >= count {
            break;
        }
    }
    picked.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
    picked
}

fn parse_csv(line: &str) -> Vec<f64> {
    line.split(',')
        .filter_map(|x| x.trim().parse::<f64>().ok())
        .collect()
}

fn main() {
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input).unwrap();
    let mut lines = input.lines();
    let head: Vec<&str> = lines.next().unwrap_or("").split_whitespace().collect();
    if head.len() < 5 {
        eprintln!("neetclip-core: bad header");
        std::process::exit(2);
    }
    let duration: f64 = head[0].parse().unwrap_or(0.0);
    let count: usize = head[1].parse().unwrap_or(3);
    let min_len: f64 = head[2].parse().unwrap_or(20.0);
    let max_len: f64 = head[3].parse().unwrap_or(60.0);
    let mode = head[4];
    let energy = parse_csv(lines.next().unwrap_or(""));
    let cue_hits: Vec<(f64, f64)> = lines
        .next()
        .unwrap_or("")
        .split(',')
        .filter_map(|pair| {
            let mut it = pair.split(':');
            Some((it.next()?.trim().parse().ok()?, it.next()?.trim().parse().ok()?))
        })
        .collect();
    let cuts = parse_csv(lines.next().unwrap_or(""));
    for (start, end, score) in
        score_moments(duration, &energy, &cue_hits, &cuts, count, min_len, max_len, mode)
    {
        println!("{start:.2} {end:.2} {score:.2}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn picks_loud_keyword_window() {
        let mut energy = vec![-40.0; 90];
        for e in energy.iter_mut().take(55).skip(40) {
            *e = -8.0;
        }
        let moments = score_moments(
            90.0, &energy, &[(42.0, 3.0)], &[43.0], 2, 20.0, 30.0, "balanced");
        assert!(!moments.is_empty());
        assert!(moments.iter().any(|&(s, e, _)| s <= 42.0 && 42.0 <= e));
        for pair in moments.windows(2) {
            assert!(pair[0].1 <= pair[1].0, "no overlap");
        }
    }

    #[test]
    fn empty_duration_is_empty() {
        assert!(score_moments(0.0, &[], &[], &[], 3, 20.0, 60.0, "action").is_empty());
    }
}
