// Sorts the lines of standard input, as a Rust programmer would. The sort of the standard library keeps equal lines in order.
use std::io::{self, Read, Write};

fn main() -> io::Result<()> {
    let mut text = Vec::new();
    io::stdin().read_to_end(&mut text)?;
    if text.last().is_some_and(|byte| *byte != b'\n') {
        text.push(b'\n');
    }
    let mut lines: Vec<&[u8]> = text.split_inclusive(|byte| *byte == b'\n').map(|line| &line[..line.len() - 1]).collect();
    lines.sort();
    let mut out = Vec::with_capacity(text.len());
    for line in lines {
        out.extend_from_slice(line);
        out.push(b'\n');
    }
    io::stdout().write_all(&out)
}
