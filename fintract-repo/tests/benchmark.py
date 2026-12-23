"""Local synthetic workload. No application database or network needed."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from tempfile import TemporaryDirectory
from time import perf_counter
from pathlib import Path
from sqlalchemy.orm import Session
from sqlalchemy import create_engine, insert
from app.database import Base
from app.models import Expense, User, CATEGORIES
from app.routers.analytics import overview
from app.routers.budget import get_budget
from app.routers.forecast import savings


def run(engine, n):
    start=perf_counter()
    with Session(engine) as db:
        user=db.get(User,1)
        if n%3==0:
            assert overview(db,user)["spending"][-1] == 30000
        elif n%3==1:
            assert get_budget(db,user)["current_spend"] == 30000
        else:
            assert savings("balanced",db,user)["backtest"]["windows"] > 0
    return (perf_counter()-start)*1000


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        engine=create_engine("sqlite:///"+str(Path(tmp)/"load.db"))
        Base.metadata.create_all(engine)
        today=date.today()
        with Session(engine) as db:
            db.add(User(id=1,email="test@example.org",hashed_password="unused",monthly_income=50000))
            db.flush()
            for offset in range(0,100000,5000):
                db.execute(insert(Expense),[dict(user_id=1,description="Example",category=CATEGORIES[i%9],
                    amount=10,spent_on=today-timedelta(days=i%1000)) for i in range(offset,offset+5000)])
            db.commit()
        with ThreadPoolExecutor(max_workers=4) as pool:
            timings=sorted(pool.map(lambda n: run(engine,n),range(60)))
        print("100000 rows, 4 threads, 60 analytics calls, median %.1f ms, p95 %.1f ms"%(timings[29],timings[56]))
        engine.dispose()
