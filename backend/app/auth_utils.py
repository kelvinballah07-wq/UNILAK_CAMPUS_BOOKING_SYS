from functools import wraps

from flask_jwt_extended import current_user, verify_jwt_in_request

from .utils import ApiError


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        if current_user is None:
            raise ApiError("Your account no longer exists.", 401)
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            if current_user is None:
                raise ApiError("Your account no longer exists.", 401)
            if current_user.role not in roles:
                raise ApiError("You do not have permission to do this.", 403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


staff_required = roles_required("staff", "admin")
admin_required = roles_required("admin")
