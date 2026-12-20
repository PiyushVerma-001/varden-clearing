"""Uniform-price cross for auction-only orders. See AUCTION.md."""
from .engine import Trade


def uncross(event: dict) -> list[Trade]:
    return []
