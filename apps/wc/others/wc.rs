use std::io::{self, Read};

fn is_space(byte: u8) -> bool {
    byte == 32 || (9..=13).contains(&byte)
}

fn main() -> io::Result<()> {
    let mut block = [0u8; 65536];
    let (mut lines, mut words, mut bytes) = (0i64, 0i64, 0i64);
    let mut in_word = false;
    let mut input = io::stdin().lock();
    loop {
        let size = input.read(&mut block)?;
        if size == 0 {
            break;
        }
        for &byte in &block[..size] {
            if byte == 10 {
                lines += 1;
            }
            let space = is_space(byte);
            if !space && !in_word {
                words += 1;
            }
            in_word = !space;
        }
        bytes += size as i64;
    }
    println!("{lines}\n{words}\n{bytes}");
    Ok(())
}
