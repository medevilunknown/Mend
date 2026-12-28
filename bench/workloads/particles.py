class Particle:
    __slots__ = ('x', 'y', 'vx', 'vy')

    def __init__(self, x, y, vx, vy):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy


def move_one(p):
    p.x += p.vx
    p.y += p.vy
    if p.x < 0 or p.x >= 1000000:
        p.vx = -p.vx
        p.x += p.vx
    if p.y < 0 or p.y >= 1000000:
        p.vy = -p.vy
        p.y += p.vy


def move_all(particles):
    i = 0
    while i < len(particles):
        move_one(particles[i])
        i += 1


def main():
    particles = [Particle(i * 997, i * 499, i * 37 % 2001 - 1000, i * 91 % 1501 - 750) for i in range(1000)]
    for _ in range(100000):
        move_all(particles)
    total = 0
    for p in particles:
        total += p.x * 3 + p.y + p.vx
    print(total)


main()
