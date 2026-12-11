"""The company's services as Grafana Cloud sees them: names, tiers, dependencies, and what each can do safely."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    name: str
    tier: str  # critical | standard
    deps: tuple[str, ...]
    stateless: bool
    rate_limiter: bool


def services(world: dict) -> dict[str, Service]:
    return {n: Service(n, v[0], tuple(v[1]), bool(v[2]), bool(v[3])) for n, v in world["services"].items()}


def callers(svcs: dict[str, Service], name: str) -> list[str]:
    return sorted(s.name for s in svcs.values() if name in s.deps)


def neighbours(svcs: dict[str, Service], name: str) -> list[str]:
    """Services one hop away in either direction: where collateral damage from a change shows first."""
    return sorted(set(svcs[name].deps) | set(callers(svcs, name)))
