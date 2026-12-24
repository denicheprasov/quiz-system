from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.orm import Session
from app.limiter import rate_limit
from app import models, schemas, auth, database, security
from datetime import timedelta

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
@rate_limit("5/minute")
def register(
    request: Request,
    user_data: schemas.UserCreate,
    response: Response,
    db: Session = Depends(database.get_db)
):
    try:
        db_user = db.query(models.User).filter(
            (models.User.username == user_data.username) | (models.User.email == user_data.email)
        ).first()
        if db_user:
            raise HTTPException(status_code=400, detail="Username or email already registered")

        hashed_password = auth.get_password_hash(user_data.password)
        db_user = models.User(
            username=user_data.username,
            email=user_data.email,
            hashed_password=hashed_password,
            last_name=user_data.last_name,
            first_name=user_data.first_name,
            patronymic=user_data.patronymic,
            is_teacher=False
        )
        db.add(db_user)
        db.commit()

        access_token = auth.create_access_token(
            data={"sub": user_data.username},
            expires_delta=timedelta(minutes=30)
        )

        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            samesite="lax",
            secure=False,
            max_age=1800,
            path="/"
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": db_user.id,
                "username": db_user.username,
                "email": db_user.email,
                "last_name": db_user.last_name,
                "first_name": db_user.first_name,
                "patronymic": db_user.patronymic,
                "is_teacher": db_user.is_teacher,
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def login_route(request: Request, user_data: dict, response: Response, db: Session):
    username = user_data.get("username")
    if security.is_login_locked(username):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Слишком много неудачных попыток входа. Попробуйте позже.",
        )

    user = auth.authenticate_user(db, username, user_data.get("password"))
    if not user:
        security.register_login_failure(username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    security.reset_login_failures(username)

    access_token = auth.create_access_token(
        data={"sub": user.username},
        expires_delta=timedelta(minutes=30)
    )

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=1800,
        path="/"
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "last_name": user.last_name,
            "first_name": user.first_name,
            "patronymic": user.patronymic,
            "is_teacher": user.is_teacher,
        }
    }


@router.post("/login", response_model=schemas.LoginResponse)
@rate_limit("10/minute")
def login(request: Request, user_data: dict, response: Response, db: Session = Depends(database.get_db)):
    return login_route(request, user_data, response, db)
