fn sieve(limit: i64) -> i64 {
    let mut composite = [false; 1000000];
    let mut count = 0;
    let mut n: i64 = 2;
    while n < limit {
        if !composite[n as usize] {
            count += 1;
            let mut multiple = n * n;
            while multiple < limit {
                composite[multiple as usize] = true;
                multiple += n;
            }
        }
        n += 1;
    }
    count
}
fn main() {
    let mut total = 0;
    let mut round = 0;
    while round < 30 {
        total += sieve(1000000 - round * 1000);
        round += 1;
    }
    println!("{total}");
}
