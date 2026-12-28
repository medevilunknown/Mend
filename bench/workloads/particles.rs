#[derive(Clone, Copy)]
struct Particle { x: i64, y: i64, vx: i64, vy: i64 }

fn move_one(p: &mut Particle) {
    p.x += p.vx;
    p.y += p.vy;
    if p.x < 0 || p.x >= 1000000 {
        p.vx = -p.vx;
        p.x += p.vx;
    }
    if p.y < 0 || p.y >= 1000000 {
        p.vy = -p.vy;
        p.y += p.vy;
    }
}
fn move_all(particles: &mut [Particle; 1000]) {
    let mut i: i64 = 0;
    while i < 1000 {
        move_one(&mut particles[i as usize]);
        i += 1;
    }
}
fn main() {
    let mut particles = [Particle { x: 0, y: 0, vx: 0, vy: 0 }; 1000];
    let mut i: i64 = 0;
    while i < 1000 {
        particles[i as usize] = Particle { x: i * 997, y: i * 499, vx: i * 37 % 2001 - 1000, vy: i * 91 % 1501 - 750 };
        i += 1;
    }
    let mut step = 0;
    while step < 100000 {
        move_all(&mut particles);
        step += 1;
    }
    let mut total: i64 = 0;
    for p in &particles {
        total += p.x * 3 + p.y + p.vx;
    }
    println!("{total}");
}
