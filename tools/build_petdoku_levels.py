"""Build the Petdoku campaign. One pet per color, row, and column, and pets cannot touch."""

import random
import time


SIZES = (4, 5, 6, 7)
PER_SIZE = 10
TARGET = {
    (0, size): PER_SIZE for size in SIZES
}
TARGET.update({(1, size): PER_SIZE for size in SIZES})
TARGET.update({(2, size): PER_SIZE for size in SIZES})


def neighbors(cell, size):
    row, col = divmod(cell, size)
    found = []
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        rr, cc = row + dr, col + dc
        if 0 <= rr < size and 0 <= cc < size:
            found.append(rr * size + cc)
    return found


def touches(cell, other, size):
    row, col = divmod(cell, size)
    rr, cc = divmod(other, size)
    return max(abs(row - rr), abs(col - cc)) <= 1


def permutations(size):
    found = []

    def walk(cols):
        if len(cols) == size:
            found.append(list(cols))
            return
        for col in range(size):
            if col in cols:
                continue
            if cols and abs(cols[-1] - col) < 2:
                continue
            cols.append(col)
            walk(cols)
            cols.pop()

    walk([])
    return found


PERMS = {size: permutations(size) for size in SIZES}


def connected(regions, size):
    for region in range(size):
        cells = [index for index, value in enumerate(regions) if value == region]
        if not cells:
            return False
        seen = {cells[0]}
        stack = [cells[0]]
        while stack:
            current = stack.pop()
            for other in neighbors(current, size):
                if regions[other] == region and other not in seen:
                    seen.add(other)
                    stack.append(other)
        if len(seen) != len(cells):
            return False
    return True


def place(marks, regions, size, cell):
    if marks[cell] != 0:
        return False
    marks[cell] = 2
    row, col = divmod(cell, size)
    region = regions[cell]
    total = size * size
    for other in range(total):
        if other == cell or marks[other] != 0:
            continue
        rr, cc = divmod(other, size)
        if rr == row or cc == col or regions[other] == region or max(abs(rr - row), abs(cc - col)) <= 1:
            marks[other] = 1
    return True


def single(marks, regions, size):
    total = size * size
    for region in range(size):
        open_cells = []
        has_pet = False
        for index in range(total):
            if regions[index] != region:
                continue
            if marks[index] == 2:
                has_pet = True
            elif marks[index] == 0:
                open_cells.append(index)
        if has_pet:
            continue
        if len(open_cells) == 1:
            return open_cells[0]
        if not open_cells:
            return "dead"
    for row in range(size):
        open_cells = []
        has_pet = False
        for col in range(size):
            index = row * size + col
            if marks[index] == 2:
                has_pet = True
            elif marks[index] == 0:
                open_cells.append(index)
        if has_pet:
            continue
        if len(open_cells) == 1:
            return open_cells[0]
        if not open_cells:
            return "dead"
    for col in range(size):
        open_cells = []
        has_pet = False
        for row in range(size):
            index = row * size + col
            if marks[index] == 2:
                has_pet = True
            elif marks[index] == 0:
                open_cells.append(index)
        if has_pet:
            continue
        if len(open_cells) == 1:
            return open_cells[0]
        if not open_cells:
            return "dead"
    return None


def line_lock(marks, regions, size):
    total = size * size
    crosses = []
    for region in range(size):
        open_cells = [index for index in range(total) if regions[index] == region and marks[index] == 0]
        if len(open_cells) < 2:
            continue
        rows = {index // size for index in open_cells}
        cols = {index % size for index in open_cells}
        if len(rows) == 1:
            row = next(iter(rows))
            for col in range(size):
                index = row * size + col
                if marks[index] == 0 and regions[index] != region:
                    crosses.append(index)
        if len(cols) == 1:
            col = next(iter(cols))
            for row in range(size):
                index = row * size + col
                if marks[index] == 0 and regions[index] != region:
                    crosses.append(index)
    if not crosses:
        return None
    return list(dict.fromkeys(crosses))


def run(marks, regions, size, tier):
    placed = sum(1 for mark in marks if mark == 2)
    while placed < size:
        found = single(marks, regions, size)
        if found == "dead":
            return "dead"
        if found is not None:
            place(marks, regions, size, found)
            placed += 1
            continue
        if tier >= 1:
            crosses = line_lock(marks, regions, size)
            if crosses:
                for index in crosses:
                    marks[index] = 1
                continue
        if tier >= 2:
            doomed = []
            open_cells = [index for index, mark in enumerate(marks) if mark == 0]
            for cell in open_cells:
                trial = marks[:]
                place(trial, regions, size, cell)
                if run(trial, regions, size, 1) == "dead":
                    doomed.append(cell)
            if doomed:
                for index in doomed:
                    marks[index] = 1
                continue
        break
    if placed == size and single(marks, regions, size) != "dead":
        return "solved"
    if single(marks, regions, size) == "dead":
        return "dead"
    return "stuck"


def classify(regions, size):
    for tier in range(3):
        if run([0] * (size * size), regions, size, tier) == "solved":
            return tier
    return None


def singletons(regions, size):
    return sum(1 for region in range(size) if regions.count(region) == 1)


def visible_line(regions, size):
    for region in range(size):
        cells = [index for index, value in enumerate(regions) if value == region]
        if len(cells) < 2:
            continue
        rows = {index // size for index in cells}
        cols = {index % size for index in cells}
        if len(rows) == 1 or len(cols) == 1:
            return True
    return False


def grow(pets, size, rng, frozen, bias):
    total = size * size
    regions = [-1] * total
    for region, cell in enumerate(pets):
        regions[cell] = region
    guard = 0
    while any(value < 0 for value in regions) and guard < total * 12:
        guard += 1
        order = list(range(total))
        rng.shuffle(order)
        for cell in order:
            if regions[cell] >= 0:
                continue
            options = []
            row, col = divmod(cell, size)
            for other in neighbors(cell, size):
                region = regions[other]
                if region < 0 or region in frozen:
                    continue
                kind = bias.get(region, "any")
                pet_row, pet_col = divmod(pets[region], size)
                if kind == "row" and row != pet_row:
                    continue
                if kind == "col" and col != pet_col:
                    continue
                options.append(region)
            if options:
                regions[cell] = rng.choice(options)
    if any(value < 0 for value in regions) or not connected(regions, size):
        return None
    return regions


def paint(regions, size):
    lines = []
    for row in range(size):
        lines.append("".join(str(regions[row * size + col]) for col in range(size)))
    return "\n".join(lines)


def main():
    rng = random.Random(20261119)
    boards = {key: [] for key in TARGET}
    seen = set()
    started = time.time()
    jobs = []
    for size in SIZES:
        jobs.append((size, 0, "alone"))
        jobs.append((size, 1, "line"))
        jobs.append((size, 2, "logic"))

    tries = {key: 0 for key in TARGET}
    limits = {(0, size): 6000 for size in SIZES}
    limits.update({(1, size): 20000 for size in SIZES})
    limits.update({(2, size): 40000 for size in SIZES})

    for size, want, style in jobs:
        key = (want, size)
        while len(boards[key]) < TARGET[key] and tries[key] < limits[key]:
            tries[key] += 1
            pets_cols = rng.choice(PERMS[size])
            pets = [row * size + col for row, col in enumerate(pets_cols)]
            if style == "alone":
                frozen_count = size - 1 - (len(boards[key]) % (size - 1))
            else:
                frozen_count = 0
            frozen = set(range(frozen_count))
            bias = {}
            if style == "line":
                picks = list(range(size))
                rng.shuffle(picks)
                span = rng.randint(1, max(1, size // 2))
                for region in picks[:span]:
                    bias[region] = rng.choice(("row", "col"))
            elif style == "logic":
                if rng.random() < 0.35:
                    bias[rng.randrange(size)] = rng.choice(("row", "col"))
            regions = grow(pets, size, rng, frozen, bias)
            if regions is None:
                continue
            tier = classify(regions, size)
            if tier != want:
                continue
            if want == 0 and singletons(regions, size) < 1:
                continue
            if want == 1 and not visible_line(regions, size):
                continue
            if want == 2 and singletons(regions, size) > 0:
                continue
            text = "".join(str(value) for value in regions)
            if text in seen:
                continue
            seen.add(text)
            boards[key].append((singletons(regions, size), text, regions))
            if len(boards[key]) in (1, TARGET[key]) or len(boards[key]) % 5 == 0:
                print(f"tier {want} size {size}: {len(boards[key])}/{TARGET[key]} tries {tries[key]}", flush=True)

    print("---")
    for key in TARGET:
        print(f"tier {key[0]} size {key[1]}: {len(boards[key])} in {tries[key]} tries")
    print(f"elapsed {time.time() - started:.1f}s")

    levels = []
    for tier in range(3):
        for size in SIZES:
            bucket = boards[(tier, size)]
            if tier == 0:
                bucket.sort(key=lambda item: (-item[0], item[1]))
            else:
                bucket.sort(key=lambda item: item[1])
            for _score, text, _regions in bucket:
                levels.append((size, tier, text))

    print(f"levels {len(levels)}")
    for index in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110):
        if index >= len(levels):
            break
        size, tier, text = levels[index]
        print(f"\nL{index + 1} size {size} tier {tier}")
        print(paint([int(ch) for ch in text], size))

    out = []
    out.append('"""Fixed Petdoku campaign. size, lesson, row-major colors."""')
    out.append("")
    out.append("LEVELS = (")
    for size, tier, text in levels:
        out.append(f'    ({size}, {tier}, "{text}"),')
    out.append(")")
    out.append("")
    path = "/home/hp/Cursor/TinyGames/games/petdoku_levels.py"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
