"""What people can do with requests for leave, and who may do it.

Every rule is checked when somebody presses a button, and not when they open the page. In between,
somebody else may have been faster. The groups of a person are those of their last login. If a
manager must lose this right at once, change the group in the login service. Then block and unblock
them: "uv run handbook block". They have to sign in again, and we learn the new groups.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from datetime import date
from uuid import UUID

from handbook_assistant.answer_check import LeaveProposal
from handbook_assistant.audit_store import Action
from handbook_assistant.chat_model import ChatModel
from handbook_assistant.errors import ApproversOnlyError, NoApproversError, WrongLeaveError
from handbook_assistant.leave_proposal import propose_leave
from handbook_assistant.leave_store import LeaveRequest, LeaveStore, WaitingRequest, wrong_dates
from handbook_assistant.session_store import User
from handbook_assistant.settings import Settings, split_names

REASON_NEEDED = "Please write why you decline it."


class LeaveDesk:
    """Prepares, sends and decides requests for leave."""

    def __init__(
        self,
        settings: Settings,
        borrow_store: Callable[[], AbstractContextManager[LeaveStore]],
        chat_model: ChatModel,
        count: Callable[[User], None],
        record: Callable[[User, Action], None],
    ) -> None:
        self._borrow_store = borrow_store
        self._chat_model = chat_model
        self._count = count
        self._record = record
        self._approvers = split_names(settings.login_leave_approvers)
        self._words = split_names(settings.leave_words)

    @property
    def is_open(self) -> bool:
        """Is there somebody who decides about requests?"""
        return bool(self._approvers)

    def is_approver(self, user: User) -> bool:
        """Does this person decide about the requests of others?"""
        return bool(self._approvers & user.reader.groups)

    def propose(self, message: str, earlier: Sequence[str]) -> LeaveProposal | None:
        """Prepare a request, if the person asks for one."""
        if not self.is_open:
            return None
        return propose_leave(self._chat_model, self._words, message, earlier, date.today())

    def read(self, user: User, only_own: bool) -> tuple[list[LeaveRequest], list[WaitingRequest]]:
        """Return the requests of this person. A manager also gets those that wait for them."""
        may_decide = self.is_approver(user) and not only_own
        with self._store() as store:
            own = store.of_user(user.id)
            to_decide = store.waiting(user.id) if may_decide else []
        if to_decide:
            self._record(user, Action.SAW_LEAVE)
        return own, to_decide

    def send(self, user: User, request_id: UUID, first_day: date, last_day: date) -> LeaveRequest:
        """Send a request. Sending the same one again is possible at any time, like for a ticket."""
        with self._store() as store:
            is_new = not store.exists(user.id, request_id)
        if is_new:
            if problem := wrong_dates(first_day, last_day, date.today()):
                raise WrongLeaveError(problem)
            self._count(user)
        with self._store() as store:
            store.create(user.id, request_id, first_day, last_day)
            return next(one for one in store.of_user(user.id) if one.id == request_id)

    def withdraw(self, user: User, request_id: UUID) -> None:
        """Take back a request that is still waiting."""
        with self._store() as store:
            store.withdraw(user.id, request_id)

    def decide(self, user: User, request_id: UUID, approved: bool, reason: str) -> None:
        """Approve or decline the request of somebody else. Only a manager may do this."""
        if not self.is_approver(user):
            raise ApproversOnlyError(f"User {user.id} does not decide about leave.")
        if not approved and not reason:
            raise WrongLeaveError(REASON_NEEDED)
        with self._store() as store:
            store.decide(user.id, request_id, approved, "" if approved else reason)

    def requests_of(self, user: User) -> list[LeaveRequest]:
        """Return what we keep, also from a time when there was still somebody to decide."""
        with self._borrow_store() as store:
            return store.of_user(user.id)

    def check_ready(self) -> None:
        """Raise an error when requests cannot be kept."""
        with self._borrow_store() as store:
            store.check_ready()

    def _store(self) -> AbstractContextManager[LeaveStore]:
        if not self.is_open:
            raise NoApproversError("LOGIN_LEAVE_APPROVERS is empty.")
        return self._borrow_store()
