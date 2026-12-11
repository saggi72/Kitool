"""Deterministic dataset splitting (M25.1 Plan B).

Splits by board id, not by image: two images of the same physical board
never land in different splits, so the test set cannot leak from the
training board.

The split is deterministic for a given seed: the board ids are sorted and
shuffled with the seed, then assigned to train/val/test by ratio.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .models import SPLIT_TEST, SPLIT_TRAIN, SPLIT_VAL, Dataset

# Default split ratios.
DEFAULT_RATIOS = (0.7, 0.2, 0.1)


@dataclass
class SplitResult:
    """Result of one split run."""

    seed: int = 42
    ratios: tuple[float, float, float] = DEFAULT_RATIOS
    board_assignments: dict[str, str] = field(default_factory=dict)
    image_counts: dict[str, int] = field(default_factory=dict)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "seed": self.seed,
            "ratios": list(self.ratios),
            "board_assignments": dict(self.board_assignments),
            "image_counts": dict(self.image_counts),
        }


def split_dataset(
    dataset: Dataset,
    seed: int = 42,
    ratios: tuple[float, float, float] = DEFAULT_RATIOS,
) -> SplitResult:
    """Assign every image to train/val/test by board id.

    An image without a board id is its own board: the image id is used as
    the grouping key.
    """
    result = SplitResult(seed=seed, ratios=ratios)
    if not dataset.images:
        result.status = "NOT_VERIFIED"
        return result

    total = sum(ratios)
    if total <= 0:
        result.status = "NOT_VERIFIED"
        return result
    train_ratio, val_ratio, _ = (r / total for r in ratios)

    # Group the images by board.
    boards: dict[str, list] = {}
    for image in dataset.images:
        key = image.board_id or image.image_id
        boards.setdefault(key, []).append(image)

    board_ids = sorted(boards)
    random.Random(seed).shuffle(board_ids)

    train_limit = int(len(board_ids) * train_ratio)
    val_limit = train_limit + int(len(board_ids) * val_ratio)
    for index, board_id in enumerate(board_ids):
        if index < train_limit:
            split = SPLIT_TRAIN
        elif index < val_limit:
            split = SPLIT_VAL
        else:
            split = SPLIT_TEST
        result.board_assignments[board_id] = split
        for image in boards[board_id]:
            image.split = split

    counts = {SPLIT_TRAIN: 0, SPLIT_VAL: 0, SPLIT_TEST: 0}
    for image in dataset.images:
        counts[image.split] = counts.get(image.split, 0) + 1
    result.image_counts = counts
    return result


def check_leakage(dataset: Dataset) -> list[str]:
    """Report boards that appear in more than one split."""
    splits_by_board: dict[str, set[str]] = {}
    for image in dataset.images:
        key = image.board_id or image.image_id
        splits_by_board.setdefault(key, set()).add(image.split)
    return [
        f"Board {board} appears in splits: {', '.join(sorted(splits))}"
        for board, splits in splits_by_board.items()
        if len(splits) > 1
    ]
