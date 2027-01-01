"""Optional, local-only experimental regulatory assistant."""

from collections import deque
from dataclasses import dataclass
from datetime import date
import logging
import math
import re
import time
from typing import Literal

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QToolButton, QWidget

from feature_flags import read_boolean_setting
from user_config import get_bridge, is_managed_key
from date_display import format_display_date

logger = logging.getLogger(__name__)
ENABLED_KEY = "leafy/enabled"
POSITION_KEY = "leafy/position"
FREQUENCY_KEY = "leafy/frequency"
FREQUENCIES = {"manual": None, "normal": 30, "low": 120}
LeafyKind = Literal["none", "application", "sequence", "record", "correspondence", "dataset", "spl", "study"]
LeafyAction = Literal["show_chronology", "open_related", "open_search", "show_details"]


@dataclass(frozen=True)
class LeafyContext:
    kind: LeafyKind = "none"
    view: str = "Chronology View"
    sequence_numbers: tuple[str, ...] = ()
    sequence_number: str = ""
    document_count: int | None = None
    associated_sequence: str = ""
    dataset_variables: int | None = None
    dataset_min_records: int | None = None
    dataset_max_records: int | None = None
    spl_sections: int | None = None
    spl_tables: int | None = None
    spl_ndcs: int | None = None
    spl_product: str = ""
    spl_ndc_examples: tuple[str, ...] = ()
    spl_section_titles: tuple[str, ...] = ()
    spl_packages: int | None = None
    dataset_variable_names: tuple[str, ...] = ()
    dataset_type: str = ""
    dataset_has_define: bool | None = None
    dataset_related_documents: int | None = None
    related_links: int | None = None
    can_open_related: bool = False
    related_labeling_links: int = 0
    related_dataset_links: int = 0
    cluster_date: date | None = None
    cluster_count: int = 0
    upcoming_count: int = 0
    upcoming_date: date | None = None
    planned_date: date | None = None


@dataclass(frozen=True)
class LeafyObservation:
    text: str
    action: LeafyAction | None = None


def suggestions_for(context: LeafyContext) -> tuple[LeafyObservation, ...]:
    """Describe loaded facts without inferring regulatory deadlines or compliance."""
    messages: list[LeafyObservation] = []

    def add(text: str, action: LeafyAction | None = None) -> None:
        messages.append(LeafyObservation(text, action))

    if context.kind == "spl":
        if (context.spl_sections is not None and context.spl_tables is not None
                and context.spl_ndcs is not None):
            add("This label has {} sections, {} tables, and {} NDCs.".format(
                context.spl_sections, context.spl_tables, context.spl_ndcs))
        else:
            add("This SPL document has a readable labeling view.")
        if context.spl_product:
            add("The labeling identifies the product as {}.".format(context.spl_product))
        if context.spl_ndc_examples:
            add("NDCs listed in this label include {}.".format(", ".join(context.spl_ndc_examples)))
        if context.spl_section_titles:
            add("Labeling sections include {}.".format(", ".join(context.spl_section_titles)))
        if context.spl_packages is not None:
            add("This label describes {} package entries.".format(context.spl_packages))
        add("Right-click a labeling section to link it to another record.")
        add("The Original XML tab preserves access to the source labeling.")
    elif context.kind == "dataset":
        if (context.dataset_variables is not None and context.dataset_min_records is not None
                and context.dataset_max_records is not None):
            if context.dataset_min_records == context.dataset_max_records:
                records = "{:,} records".format(context.dataset_min_records)
            else:
                records = "{:,}-{:,} possible records (XPT padding is ambiguous)".format(
                    context.dataset_min_records, context.dataset_max_records)
            add("This dataset has {} variables and {}.".format(context.dataset_variables, records))
        else:
            add("Dataset Summary can show variables and record counts.")
        if context.dataset_variable_names:
            add("The selected dataset includes variables {}.".format(", ".join(context.dataset_variable_names)))
        if context.dataset_has_define is True:
            add("The selected dataset has matching Define-XML metadata{}.".format(
                " and is identified as " + context.dataset_type if context.dataset_type and context.dataset_type != "Unknown" else ""))
        elif context.dataset_has_define is False:
            add("No matching Define-XML metadata was loaded for this dataset.")
        if context.dataset_related_documents:
            add("Dataset metadata identifies {} related document{} in the Dataset Summary.".format(
                context.dataset_related_documents, "" if context.dataset_related_documents == 1 else "s"))
        add("Related Records can connect this dataset to supporting documents.")
    elif context.kind == "correspondence":
        add("Correspondence can be linked to a submission or labeling section.")
        if context.associated_sequence:
            add("Record metadata associates this item with sequence {}.".format(context.associated_sequence))
        add("Record Details can store local notes about this correspondence.", "show_details")
    elif context.kind == "sequence":
        if context.document_count is None:
            add("Sequence {} is selected.".format(context.sequence_number))
        else:
            add("Sequence {} contains {} indexed documents.".format(
                context.sequence_number, context.document_count))
        add("Chronology View places submissions alongside other dated records.", "show_chronology")
        add("Search can look across the current sequence or application.", "open_search")
    elif context.kind == "study":
        add("Study View groups documents using their study-tagging information.")
        add("Search can help locate related study documents.", "open_search")
    elif context.kind == "application":
        count = len(context.sequence_numbers)
        add("This application has {} loaded submission sequence{}.".format(
            count, "" if count == 1 else "s"))
        numbers = sorted({int(value) for value in context.sequence_numbers
                          if re.fullmatch(r"[0-9]{4}", value)})
        if len(numbers) > 1:
            present = set(numbers)
            gaps = [value for value in range(numbers[0], numbers[-1] + 1) if value not in present]
            if gaps:
                sample = ", ".join("{:04d}".format(value) for value in gaps[:3])
                if len(gaps) > 3:
                    sample += ", ..."
                add("Loaded sequence numbers have gaps ({}); gaps do not necessarily mean missing submissions.".format(sample))
        if context.cluster_date is not None and context.cluster_count > 1:
            add("{} timeline entries share the record date {}.".format(
                context.cluster_count, format_display_date(context.cluster_date)), "show_chronology")
        if context.upcoming_date is not None and context.upcoming_count:
            add("{} planned record{} in a linked folder {} dated within 15 days; the earliest date is {}. Record dates are not necessarily deadlines.".format(
                context.upcoming_count, "" if context.upcoming_count == 1 else "s",
                "is" if context.upcoming_count == 1 else "are",
                format_display_date(context.upcoming_date)), "show_chronology")
        add("Search can look across the loaded application.", "open_search")
    elif context.kind == "record":
        if context.sequence_number:
            add("This record is associated with sequence {}.".format(context.sequence_number))
        elif context.associated_sequence:
            add("Record metadata associates this item with sequence {}.".format(context.associated_sequence))
        else:
            add("Record Details contains local Notes and Status for this item.", "show_details")
        add("Use Record Details to review the available date, description, and file path.", "show_details")
        add("Search can find text in supported documents.", "open_search")
    else:
        add("Select a record for a contextual observation.")
        add("Search can find information across loaded applications.", "open_search")
    if context.view == "Chronology View" and context.kind == "application":
        add("Chronology combines loaded submissions and other dated records.", "show_chronology")
    elif context.view != "Chronology View" and context.kind != "none":
        add("Chronology View shows the application chronology.", "show_chronology")
    if context.planned_date is not None:
        add("This planned record is dated {} (within 15 days). Its record date is not necessarily a deadline.".format(
            format_display_date(context.planned_date)), "show_details")
    if context.related_links:
        add("This record has {} saved user link{} to review.".format(
            context.related_links, "" if context.related_links == 1 else "s"), "open_related")
        if context.related_labeling_links:
            add("A saved link points to a labeling location.", "open_related")
        if context.related_dataset_links:
            add("A saved link points to a dataset file.", "open_related")
    elif context.can_open_related:
        add("You can review user links for this record.", "open_related")
    return tuple(messages)


def observations_for(context: LeafyContext) -> tuple[str, ...]:
    return tuple(observation.text for observation in suggestions_for(context))


class LeafyAssistant(QWidget):
    state_changed = Signal()
    notice = Signal(str)
    action_requested = Signal(str)

    def __init__(self, parent: QWidget, settings: QSettings) -> None:
        super().__init__(parent)
        self.settings = settings
        self.enabled = False
        self.session_hidden = False
        self._position_loaded = False
        self._preferred_position: QPoint | None = None
        self._drag_offset: QPoint | None = None
        self._drag_origin: QPoint | None = None
        self._dragged = False
        self._context = LeafyContext()
        self.frequency = "normal"
        self._observations = suggestions_for(self._context)
        self._messages = tuple(item.text for item in self._observations)
        self._message_index = 0
        self._recent: deque[str] = deque(maxlen=6)
        self._last_automatic: float | None = None
        self._animation_names = ("blink", "bounce", "eyebrow", "hop")
        self._animation_index = 0
        self._animation = ""
        self._frame = 0
        self.setFixedSize(100, 110)
        self.setObjectName("leafyAssistant")
        self.setAccessibleName("Leafy regulatory assistant")
        self.setToolTip("Leafy: drag to move; click for another observation.")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QWidget#leafyAssistant { background: transparent; border: none; }")
        self.close_button = QToolButton(self)
        self.close_button.setText("X")
        self.close_button.setAccessibleName("Hide Leafy for this session")
        self.close_button.setToolTip("Hide Leafy for this session")
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setGeometry(78, 0, 20, 20)
        self.close_button.clicked.connect(self.hide_for_session)
        self.bubble = QLabel(parent)
        self.bubble.setObjectName("leafyBubble")
        self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        self.bubble.setWordWrap(True)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.bubble.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bubble.setStyleSheet(
            "QLabel#leafyBubble { background: #fffce7; color: #233323; "
            "border: 1px solid #718069; border-radius: 6px; padding: 7px; }"
        )
        self.bubble.hide()
        self.action_button = QToolButton(parent)
        self.action_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.action_button.setToolTip("Perform this optional navigation action")
        self.action_button.clicked.connect(self._activate_action)
        self.action_button.hide()
        self.idle_timer = QTimer(self)
        self.idle_timer.setSingleShot(True)
        self.idle_timer.setInterval(14000)
        self.idle_timer.timeout.connect(self._start_idle)
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(70)
        self.animation_timer.timeout.connect(self._advance_animation)
        self.bubble_timer = QTimer(self)
        self.bubble_timer.setSingleShot(True)
        self.bubble_timer.setInterval(8000)
        self.bubble_timer.timeout.connect(self._hide_observation)
        self.observation_timer = QTimer(self)
        self.observation_timer.setSingleShot(True)
        self.observation_timer.timeout.connect(self._automatic_observation)
        parent.installEventFilter(self)
        self.hide()

    @property
    def active(self) -> bool:
        return self.enabled and not self.session_hidden

    def load_settings(self) -> None:
        try:
            self.enabled = read_boolean_setting(self.settings, ENABLED_KEY, False)
        except ValueError:
            logger.warning("Invalid Leafy enable setting.")
            self.notice.emit("Leafy is disabled because its saved setting is invalid.")
            self.enabled = False
        bridge = get_bridge(self.settings)
        frequency = (bridge.value(FREQUENCY_KEY, "normal")
                     if bridge is not None else self.settings.value(FREQUENCY_KEY, "normal"))
        if isinstance(frequency, str) and frequency in FREQUENCIES:
            self.frequency = frequency
        else:
            logger.warning("Invalid Leafy frequency setting.")
            self.notice.emit("Leafy's saved observation frequency is invalid; Normal is in use.")
        value = self.settings.value(POSITION_KEY)
        if value is not None:
            if isinstance(value, QPoint):
                self._preferred_position = QPoint(value)
                self._position_loaded = True
            else:
                logger.warning("Invalid Leafy position setting.")
                self.notice.emit("Leafy's saved position is invalid; the default position is in use.")
        self._apply_visibility()

    def _save(self, key: str, value: object) -> bool:
        bridge = get_bridge(self.settings)
        if bridge is not None and is_managed_key(key):
            try:
                bridge.set_values({key: value})
                return True
            except OSError:
                logger.error("Unable to save Leafy settings.")
                self.notice.emit("Unable to save Leafy settings.")
                return False
        existed = self.settings.contains(key)
        previous = self.settings.value(key)
        self.settings.setValue(key, value)
        self.settings.sync()
        if self.settings.status() == QSettings.Status.NoError:
            return True
        if existed:
            self.settings.setValue(key, previous)
        else:
            self.settings.remove(key)
        self.settings.sync()
        logger.error("Unable to save Leafy settings.")
        self.notice.emit("Unable to save Leafy settings.")
        return False

    def set_enabled(self, enabled: bool) -> None:
        if self.enabled == enabled:
            self.state_changed.emit()
            return
        if not self._save(ENABLED_KEY, enabled):
            self.state_changed.emit()
            return
        self.enabled = enabled
        self.session_hidden = False
        self._apply_visibility()

    def hide_for_session(self) -> None:
        if self.enabled:
            self.session_hidden = True
            self._apply_visibility()

    def show_for_session(self) -> None:
        if self.enabled:
            self.session_hidden = False
            self._apply_visibility()

    def set_frequency(self, frequency: str) -> None:
        if frequency not in FREQUENCIES:
            raise ValueError("Invalid Leafy observation frequency.")
        if self.frequency != frequency and self._save(FREQUENCY_KEY, frequency):
            self.frequency = frequency
        self.observation_timer.stop()
        self.state_changed.emit()
        if self.active and self.frequency != "manual":
            self._schedule_observation()

    def shutdown(self) -> None:
        self.idle_timer.stop()
        self.animation_timer.stop()
        self.bubble_timer.stop()
        self.observation_timer.stop()
        self._hide_observation()
        self.hide()

    def _apply_visibility(self) -> None:
        if self.active:
            self._place()
            self.show()
            self.raise_()
            self.idle_timer.start()
        else:
            self.idle_timer.stop()
            self.animation_timer.stop()
            self.bubble_timer.stop()
            self.observation_timer.stop()
            self._animation = ""
            self._hide_observation()
            self.hide()
        self.state_changed.emit()

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        if not self._position_loaded:
            self._preferred_position = QPoint(max(0, parent.width() - self.width() - 24),
                                              max(0, parent.height() - self.height() - 45))
            self._position_loaded = True
        position = self._preferred_position if self._preferred_position is not None else self.pos()
        self.move(max(0, min(position.x(), max(0, parent.width() - self.width()))),
                  max(0, min(position.y(), max(0, parent.height() - self.height()))))
        self._place_bubble()

    def _place_bubble(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        width = min(240, max(100, parent.width() - 8))
        self.bubble.setFixedWidth(width)
        self.bubble.adjustSize()
        x = self.x() - width - 8 if self.x() >= width + 8 else self.x() + self.width() + 8
        x = max(0, min(x, max(0, parent.width() - width)))
        y = max(0, min(self.y(), max(0, parent.height() - self.bubble.height())))
        self.bubble.move(x, y)
        self.action_button.adjustSize()
        button_x = max(0, min(x, max(0, parent.width() - self.action_button.width())))
        button_y = y + self.bubble.height() + 2
        if button_y + self.action_button.height() > parent.height():
            button_y = max(0, y - self.action_button.height() - 2)
        self.action_button.move(button_x, button_y)

    def set_context(self, context: LeafyContext) -> None:
        if context == self._context:
            if self.active and not self.observation_timer.isActive():
                self._schedule_observation()
            return
        self._hide_observation()
        self._context = context
        self._observations = suggestions_for(context)
        self._messages = tuple(item.text for item in self._observations)
        self._message_index = 0
        if self.active:
            self._schedule_observation()

    def _schedule_observation(self) -> None:
        interval = FREQUENCIES[self.frequency]
        if not self.active or interval is None or self._context.kind == "none":
            self.observation_timer.stop()
            return
        elapsed = time.monotonic() - self._last_automatic if self._last_automatic is not None else interval
        self.observation_timer.start(max(0, math.ceil((interval - elapsed) * 1000)))

    def _automatic_observation(self) -> None:
        if self.active and self.frequency != "manual":
            self._show_observation()
            self._last_automatic = time.monotonic()
            self._schedule_observation()

    def _hide_observation(self) -> None:
        self.bubble_timer.stop()
        self.bubble.hide()
        self.action_button.hide()

    def clear_observation(self) -> None:
        self._hide_observation()

    def _show_observation(self) -> None:
        if not self.active:
            return
        indices = [(self._message_index + offset) % len(self._observations)
                   for offset in range(len(self._observations))]
        available = [index for index in indices if self._observations[index].text not in self._recent]
        if available:
            self._message_index = available[0]
        else:
            recent = list(self._recent)
            self._message_index = min(indices, key=lambda index: max(
                position for position, text in enumerate(recent)
                if text == self._observations[index].text))
        observation = self._observations[self._message_index]
        self._recent.append(observation.text)
        self.bubble.setText(observation.text)
        labels = {"show_chronology": "Show Chronology", "open_related": "Open Related Records",
                  "open_search": "Open Search", "show_details": "Show Record Details"}
        self.action_button.setText(labels[observation.action] if observation.action else "")
        self._place_bubble()
        self.bubble.show()
        self.bubble.raise_()
        self.action_button.setVisible(observation.action is not None)
        self.action_button.raise_()
        self.raise_()
        self.bubble_timer.start()

    def _activate_action(self) -> None:
        action = self._observations[self._message_index].action
        self._hide_observation()
        if self.active and action is not None:
            self.action_requested.emit(action)

    def _start_idle(self) -> None:
        if not self.active:
            return
        self._animation = self._animation_names[self._animation_index]
        self._animation_index = (self._animation_index + 1) % len(self._animation_names)
        self._frame = 0
        self.animation_timer.start()
        self.update()

    def _advance_animation(self) -> None:
        self._frame += 1
        if self._frame >= 9:
            self.animation_timer.stop()
            self._animation = ""
            if self.active:
                self.idle_timer.start()
        self.update()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize and self.active:
            self._place()
            self.raise_()
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.mapToGlobal(QPoint())
            self._drag_origin = event.globalPosition().toPoint()
            self._dragged = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            parent = self.parentWidget()
            if parent is not None:
                position = parent.mapFromGlobal(event.globalPosition().toPoint() - self._drag_offset)
                if self._drag_origin is not None and (
                    event.globalPosition().toPoint() - self._drag_origin
                ).manhattanLength() > 2:
                    self._dragged = True
                self._preferred_position = position
                self._place()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            self._drag_origin = None
            if self._dragged:
                self._preferred_position = self.pos()
                self._save(POSITION_KEY, self.pos())
            else:
                if self.bubble.isVisible():
                    self._message_index = (self._message_index + 1) % len(self._messages)
                self._show_observation()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        phase = math.sin(math.pi * self._frame / 9)
        if self._animation == "hop":
            painter.translate(0, -9 * phase)
        elif self._animation == "bounce":
            painter.translate(50, 86)
            painter.scale(1 + .08 * phase, 1 - .12 * phase)
            painter.translate(-50, -86)
        painter.setPen(QPen(QColor("#326b37"), 2))
        painter.drawLine(QPointF(48, 77), QPointF(42, 94))
        painter.drawLine(QPointF(57, 76), QPointF(64, 94))
        painter.drawLine(QPointF(42, 94), QPointF(34, 96))
        painter.drawLine(QPointF(64, 94), QPointF(72, 96))
        painter.drawLine(QPointF(29, 51), QPointF(18, 60))
        painter.drawLine(QPointF(75, 51), QPointF(87, 60))
        path = QPainterPath()
        path.moveTo(51, 5)
        path.cubicTo(87, 12, 88, 42, 75, 65)
        path.cubicTo(64, 84, 36, 84, 25, 65)
        path.cubicTo(12, 42, 16, 16, 51, 5)
        path.closeSubpath()
        painter.setPen(QPen(QColor("#2b6836"), 2))
        painter.setBrush(QColor("#81bf66"))
        painter.drawPath(path)
        painter.setPen(QPen(QColor("#5a9c53"), 1))
        painter.drawLine(QPointF(51, 10), QPointF(51, 74))
        painter.setPen(QPen(QColor("#24462c"), 2))
        eyebrow = 4 * phase if self._animation == "eyebrow" else 0
        painter.drawLine(QPointF(33, 35 - eyebrow), QPointF(43, 33 - eyebrow))
        painter.drawLine(QPointF(60, 33 - eyebrow), QPointF(70, 35 - eyebrow))
        if self._animation == "blink" and 2 <= self._frame <= 6:
            painter.drawLine(QPointF(34, 43), QPointF(43, 43))
            painter.drawLine(QPointF(60, 43), QPointF(69, 43))
        else:
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QRectF(33, 38, 12, 11))
            painter.drawEllipse(QRectF(59, 38, 12, 11))
            painter.setBrush(QColor("#24462c"))
            painter.drawEllipse(QRectF(38, 41, 4, 5))
            painter.drawEllipse(QRectF(62, 41, 4, 5))
        smile = QPainterPath(QPointF(42, 57))
        smile.quadTo(52, 66, 62, 57)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(smile)
        painter.setFont(QFont("Tahoma", 7, QFont.Weight.Bold))
        painter.drawText(QRectF(20, 98, 60, 11), Qt.AlignmentFlag.AlignCenter, "Leafy")
