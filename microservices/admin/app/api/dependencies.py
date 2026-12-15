from fastapi import Request

from app.clients.upstream import Upstreams


def get_upstreams(request: Request) -> Upstreams:
    return request.app.state.upstreams
