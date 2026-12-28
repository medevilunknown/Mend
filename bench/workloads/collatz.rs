fn steps(start: i64) -> i64 {
    let mut n = start;
    let mut count = 0;
    while n != 1 {
        if n % 2 == 0 { n = n / 2 } else { n = n * 3 + 1 }
        count += 1;
    }
    count
}
fn main() {
    let mut best = 0;
    let mut n = 1;
    while n < 1000000 {
        let found = steps(n);
        if found > best { best = found; }
        n += 1;
    }
    println!("{best}");
}
