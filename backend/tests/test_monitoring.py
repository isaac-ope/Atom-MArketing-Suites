import unittest,time
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.database import Base
from app.models.monitoring import MarketingSchedule,MonitoringRun
from app.services.monitoring_worker import claim,abandon_interrupted,finish


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db=sessionmaker(bind=self.engine,expire_on_commit=False)()
        self.now=int(time.time())
        self.db.add(MarketingSchedule(id="s1",org_id="org",created_by="admin",name="check",
                     configuration={},interval_minutes=60,enabled=True,next_run=self.now,created_at=self.now))
        self.db.commit()

    def tearDown(self):
        self.db.close();self.engine.dispose()

    def test_claim_only_one_slot(self):
        run=claim(self.db,self.now)
        self.assertIsNotNone(run)
        self.assertIsNone(claim(self.db,self.now))
        self.assertEqual(self.db.query(MonitoringRun).count(),1)
        self.assertTrue(finish(self.db,run,"succeeded",{"report":"ok"}))
        self.assertFalse(finish(self.db,run,"failed",{"reason":"late writer"}))

    def test_crash_recovery(self):
        run=claim(self.db,self.now)
        abandon_interrupted(self.db,self.now+1000)
        self.db.expire_all()
        self.assertEqual(self.db.get(MonitoringRun,run).status,"interrupted")
        self.assertFalse(finish(self.db,run,"succeeded",{}))

    def test_disabled_not_claimed(self):
        row=self.db.get(MarketingSchedule,"s1")
        row.enabled=False;self.db.commit()
        self.assertIsNone(claim(self.db,self.now))
