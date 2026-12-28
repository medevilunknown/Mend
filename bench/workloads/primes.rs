fn is_prime(n: i64) -> bool {
    if n < 2 { return false; }
    let mut divisor = 2;
    while divisor * divisor <= n {
        if n % divisor == 0 { return false; }
        divisor += 1;
    }
    true
}
fn main() {
    let mut count: i64 = 0;
    let mut n = 0;
    while n < 1000000 {
        if is_prime(n) { count += 1; }
        n += 1;
    }
    println!("{count}");
}
