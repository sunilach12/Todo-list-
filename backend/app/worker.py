from apscheduler.schedulers.blocking import BlockingScheduler
from .reminders import process_due_reminders


def main():
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(process_due_reminders, "interval", seconds=20, id="due-reminders", max_instances=1, coalesce=True)
    scheduler.start()


if __name__ == "__main__":
    main()
