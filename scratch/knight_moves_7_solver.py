from __future__ import annotations

from dataclasses import dataclass


N = 8
START = (7, 0)
FULL_TOWER_MASK = (1 << 13) - 1

# Region ids recovered from the thick borders in the puzzle image.
REGION = [
    [0, 0, 0, 0, 0, 1, 1, 1],
    [2, 2, 2, 3, 3, 4, 4, 1],
    [2, 5, 2, 3, 3, 3, 4, 1],
    [6, 5, 5, 7, 7, 8, 4, 4],
    [6, 6, 5, 7, 7, 8, 8, 9],
    [6, 10, 5, 11, 8, 8, 12, 9],
    [6, 10, 11, 11, 11, 12, 12, 9],
    [10, 10, 10, 11, 12, 12, 9, 9],
]

# Given score clues, using zero-based (row, column) coordinates from the top left.
CLUES = {
    (7, 0): 0,
    (0, 5): 37,
    (0, 7): 1100,
    (2, 3): 23,
    (2, 5): 138,
    (3, 0): 528,
    (4, 1): 449,
    (4, 4): 16,
    (5, 1): 750,
    (5, 3): 88,
    (5, 5): 272,
    (5, 6): 1,
}

CLUE_BY_SCORE = {score: pos for pos, score in CLUES.items()}
CLUE_POSITIONS = set(CLUES)


@dataclass(frozen=True)
class State:
    move: int
    pos: tuple[int, int]
    height: int
    score: int


def cell_index(pos: tuple[int, int]) -> int:
    return pos[0] * N + pos[1]


def legal_destinations(pos: tuple[int, int], from_height: int, to_height: int):
    """3D knight moves projected onto the 8x8 board."""
    row, col = pos
    if from_height == to_height:
        deltas = [
            (1, 2),
            (2, 1),
            (-1, 2),
            (-2, 1),
            (1, -2),
            (2, -1),
            (-1, -2),
            (-2, -1),
        ]
    else:
        deltas = [(0, 2), (0, -2), (2, 0), (-2, 0)]

    for dr, dc in deltas:
        nr, nc = row + dr, col + dc
        if 0 <= nr < N and 0 <= nc < N:
            yield nr, nc


def next_score(score: int, move: int, from_height: int, to_height: int) -> int | None:
    if from_height == to_height:
        return score + move
    if from_height < to_height:
        return score * move
    if score % move:
        return None
    return score // move


def checkpoint_moves(k: int) -> set[int]:
    moves = [0, 3, 6, 9, 12, 15, 18]
    while len(moves) < len(CLUES):
        moves.append(moves[-1] + k)
    return set(moves)


def valid_checkpoint(state: State, checkpoints: set[int]) -> bool:
    if state.move in checkpoints:
        return CLUE_BY_SCORE.get(state.score) == state.pos
    return state.pos not in CLUE_POSITIONS


def onward_degree(
    pos: tuple[int, int],
    height: int,
    visited_mask: int,
) -> int:
    degree = 0
    for next_height in (1, 2):
        for nxt in legal_destinations(pos, height, next_height):
            if not (visited_mask & (1 << cell_index(nxt))):
                degree += 1
    return degree


def solve_for_k(k: int) -> list[State] | None:
    checkpoints = checkpoint_moves(k)
    last_checkpoint = max(checkpoints)

    def search(
        state: State,
        visited_mask: int,
        tower_mask: int,
        path: list[State],
    ) -> list[State] | None:
        if not valid_checkpoint(state, checkpoints):
            return None

        if state.move >= last_checkpoint and tower_mask == FULL_TOWER_MASK:
            return path

        if state.move >= 63:
            return None

        missing_towers = 13 - tower_mask.bit_count()
        if 63 - state.move < missing_towers:
            return None

        candidates = []
        next_move = state.move + 1
        for next_height in (1, 2):
            for nxt in legal_destinations(state.pos, state.height, next_height):
                bit = 1 << cell_index(nxt)
                if visited_mask & bit:
                    continue
                if next_move not in checkpoints and nxt in CLUE_POSITIONS:
                    continue

                region_id = REGION[nxt[0]][nxt[1]]
                if next_height == 2 and (tower_mask & (1 << region_id)):
                    continue

                score = next_score(state.score, next_move, state.height, next_height)
                if score is None:
                    continue

                next_state = State(next_move, nxt, next_height, score)
                if not valid_checkpoint(next_state, checkpoints):
                    continue

                degree = onward_degree(nxt, next_height, visited_mask | bit)
                candidates.append((degree, next_state, bit, region_id))

        candidates.sort(key=lambda item: item[0])

        for _, next_state, bit, region_id in candidates:
            next_tower_mask = tower_mask
            if next_state.height == 2:
                next_tower_mask |= 1 << region_id

            result = search(
                next_state,
                visited_mask | bit,
                next_tower_mask,
                path + [next_state],
            )
            if result is not None:
                return result

        return None

    for start_height in (1, 2):
        tower_mask = 0
        if start_height == 2:
            tower_mask = 1 << REGION[START[0]][START[1]]

        start = State(0, START, start_height, 0)
        result = search(start, 1 << cell_index(START), tower_mask, [start])
        if result is not None:
            return result

    return None


def neighbor_sum_answer(path: list[State]) -> tuple[int, list[tuple[tuple[int, int], int]]]:
    scores = {state.pos: state.score for state in path}
    details = []
    total = 0

    for row in range(N):
        for col in range(N):
            pos = (row, col)
            if pos in scores:
                continue

            neighbor_sum = 0
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                neighbor = (row + dr, col + dc)
                neighbor_sum += scores.get(neighbor, 0)

            details.append((pos, neighbor_sum))
            total += neighbor_sum

    return total, details


def main() -> None:
    for k in range(4, 10):
        path = solve_for_k(k)
        if path is None:
            continue

        answer, unvisited = neighbor_sum_answer(path)
        print(f"K = {k}")
        print(f"Path length = {len(path) - 1} moves")
        print("Path:")
        for state in path:
            row, col = state.pos
            print(
                f"{state.move:2d}: ({row}, {col}), "
                f"height={state.height}, score={state.score}"
            )

        print("\nUnvisited squares and neighbor sums:")
        for pos, score_sum in unvisited:
            print(f"{pos}: {score_sum}")

        print(f"\nAnswer = {answer}")
        return

    raise RuntimeError("No solution found")


if __name__ == "__main__":
    main()
