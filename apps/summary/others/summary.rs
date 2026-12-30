// The same steps as summary.mend, with the standard library for reading and writing numbers.
use std::io::{Read, Write};
use std::process::exit;

struct Column {
    name: Vec<u8>,
    numbers: i64,
    empty: i64,
    others: i64,
    total: f64,
    lost: f64,
    smallest: f64,
    largest: f64,
}

#[derive(Clone, Copy, PartialEq)]
enum State {
    Start,
    Inside,
    Quoted,
    Quote,
    Return,
}

struct Reader {
    columns: Vec<Column>,
    cell: Vec<u8>,
    state: State,
    header: bool,
    column: usize,
    line: i64,
    quote_line: i64,
}

fn refuse(reason: &str, line: i64) -> ! {
    eprintln!("summary: line {line}: {reason}");
    exit(1)
}

fn failed(error: std::io::Error) -> ! {
    eprintln!("summary: {error}");
    exit(1)
}

fn trimmed(mut cell: &[u8]) -> &[u8] {
    while let [b' ' | b'\t', rest @ ..] = cell {
        cell = rest;
    }
    while let [rest @ .., b' ' | b'\t'] = cell {
        cell = rest;
    }
    cell
}

// parse also takes words such as inf, so look at the bytes first.
fn read_number(cell: &[u8]) -> Option<f64> {
    if !cell.iter().all(|b| matches!(b, b'0'..=b'9' | b'.' | b'-' | b'+' | b'e' | b'E')) {
        return None;
    }
    std::str::from_utf8(cell).ok()?.parse().ok().filter(|x: &f64| x.is_finite())
}

impl Column {
    fn add(&mut self, cell: &[u8]) {
        let cell = trimmed(cell);
        if cell.is_empty() {
            self.empty += 1;
        } else if let Some(x) = read_number(cell) {
            self.numbers += 1;
            if x < self.smallest {
                self.smallest = x;
            }
            if x > self.largest {
                self.largest = x;
            }
            let next = self.total + x;
            self.lost += if self.total.abs() >= x.abs() { (self.total - next) + x } else { (x - next) + self.total };
            self.total = next;
        } else {
            self.others += 1;
        }
    }
}

impl Reader {
    fn end_cell(&mut self) {
        if self.header {
            let name = std::mem::take(&mut self.cell);
            self.columns.push(Column {
                name,
                numbers: 0,
                empty: 0,
                others: 0,
                total: 0.0,
                lost: 0.0,
                smallest: f64::INFINITY,
                largest: f64::NEG_INFINITY,
            });
        } else {
            match self.columns.get_mut(self.column) {
                Some(column) => column.add(&self.cell),
                None => refuse("more cells than the first line has", self.line),
            }
        }
        self.column += 1;
        self.state = State::Start;
        self.cell.clear();
    }

    fn end_line(&mut self) {
        if self.state == State::Inside && self.cell.last() == Some(&b'\r') {
            self.cell.pop();
            if self.cell.is_empty() {
                self.state = State::Start;
            }
        }
        if self.state == State::Start && self.column == 0 {
            return;
        }
        self.end_cell();
        if !self.header {
            for column in &mut self.columns[self.column..] {
                column.empty += 1;
            }
        }
        self.header = false;
        self.column = 0;
    }

    fn read(&mut self, bytes: &[u8]) {
        for &byte in bytes {
            match (self.state, byte) {
                (State::Quoted, b'"') => self.state = State::Quote,
                (State::Quoted, _) => self.cell.push(byte),
                (State::Quote, b'"') => {
                    self.cell.push(byte);
                    self.state = State::Quoted;
                }
                (_, b'\n') => self.end_line(),
                (State::Start | State::Inside | State::Quote, b',') => self.end_cell(),
                (State::Quote, b'\r') => self.state = State::Return,
                (State::Quote | State::Return, _) => refuse("text after a closing quote", self.line),
                (State::Start, b'"') => {
                    self.state = State::Quoted;
                    self.quote_line = self.line;
                }
                _ => {
                    self.cell.push(byte);
                    self.state = State::Inside;
                    if self.header && self.column == 0 && self.cell == b"\xef\xbb\xbf" {
                        self.cell.clear();
                        self.state = State::Start;
                    }
                }
            }
            self.line += i64::from(byte == b'\n');
        }
    }
}

fn add_name(out: &mut Vec<u8>, name: &[u8]) {
    if !name.iter().any(|b| b",\"\r\n".contains(b)) {
        out.extend(name);
        return;
    }
    out.push(b'"');
    for &byte in name {
        if byte == b'"' {
            out.push(byte);
        }
        out.push(byte);
    }
    out.push(b'"');
}

fn fraction(x: f64) -> String {
    if !x.is_finite() || x == 0.0 {
        return format!("{x}");
    }
    let (digits, text) = (0..17)
        .map(|digits| (digits, format!("{x:.digits$e}")))
        .find(|(_, text)| text.parse() == Ok(x))
        .expect("17 digits are always enough");
    let (start, power) = text.split_once('e').expect("there is always an e");
    let power: i32 = power.parse().expect("a number");
    if (-4..16).contains(&power) {
        return format!("{x:.*}", (digits as i32 - power).max(0) as usize);
    }
    format!("{start}e{}{:02}", if power < 0 { '-' } else { '+' }, power.abs())
}

fn main() {
    let mut reader = Reader {
        columns: Vec::new(),
        cell: Vec::new(),
        state: State::Start,
        header: true,
        column: 0,
        line: 1,
        quote_line: 0,
    };
    let mut bytes = vec![0; 65536];
    let mut input = std::io::stdin().lock();
    loop {
        match input.read(&mut bytes) {
            Ok(0) => break,
            Ok(count) => reader.read(&bytes[..count]),
            Err(error) if error.kind() == std::io::ErrorKind::Interrupted => {}
            Err(error) => failed(error),
        }
    }
    if reader.state == State::Quoted {
        refuse("a quote that is never closed", reader.quote_line);
    }
    reader.end_line();
    let mut out = b"column,numbers,empty,other,sum,average,smallest,largest\n".to_vec();
    for column in &reader.columns {
        add_name(&mut out, &column.name);
        out.extend(format!(",{},{},{}", column.numbers, column.empty, column.others).bytes());
        if column.numbers == 0 {
            out.extend(b",,,,\n");
            continue;
        }
        let total = if column.total.is_finite() { column.total + column.lost } else { column.total };
        let mut average = total / column.numbers as f64;
        if total.is_finite() {
            // The total is rounded, so the average can be just outside of the numbers.
            if average < column.smallest { average = column.smallest }
            if average > column.largest { average = column.largest }
        }
        for x in [total, average, column.smallest, column.largest] {
            out.extend(format!(",{}", fraction(x)).bytes());
        }
        out.push(b'\n');
    }
    if let Err(error) = std::io::stdout().write_all(&out) {
        failed(error);
    }
}
