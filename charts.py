'''import matplotlib
from matplotlib.pyplot import pie

# Ensure Qt5Agg backend is selected before importing Qt canvas to avoid native crashes
matplotlib.use('Qt5Agg', force=True)

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from votes import voting_manager

# ---------- Matplotlib Figure Builders (for reuse) ----------

def build_line_percentage_figure(time_series_data):
    labels = time_series_data.get('labels', [])
    series = time_series_data.get('series', [])
    fig = Figure(figsize=(6, 3))
    ax = fig.add_subplot(111)
    if not labels or not series:
        ax.text(0.5, 0.5, 'No time series data', ha='center', va='center')
    else:
        for s in series:
            ax.plot(labels, s.get('percentages', []), label=s.get('candidate_name', 'Candidate'))
        ax.set_xlabel('Time')
        ax.set_ylabel('Vote %')
        ax.set_title('Voting Percentages Over Time')
        ax.legend(loc='best')
    fig.tight_layout()
    return fig

def build_bar_results_figure(results):
    candidates = (results or {}).get('candidates', [])
    fig = Figure(figsize=(5.5, 3))
    ax = fig.add_subplot(111)
    if not candidates:
        ax.text(0.5, 0.5, 'No results data', ha='center', va='center')
    else:
        names = [c['candidate_name'] for c in candidates]
        votes = [c['votes'] for c in candidates]
        ax.bar(names, votes, color='tab:blue')
        ax.set_ylabel('Votes')
        ax.set_title('Election Results (Bar)')
        ax.tick_params(axis='x', rotation=30)
    fig.tight_layout()
    return fig

def build_pie_results_figure(results):
    candidates = (results or {}).get('candidates', [])
    fig = Figure(figsize=(4.5, 3))
    ax = fig.add_subplot(111)
    if not candidates:
        ax.text(0.5, 0.5, 'No results data', ha='center', va='center')
    else:
        names = [c['candidate_name'] for c in candidates]
        pct = [c['percentage'] for c in candidates]
        ax.pie(pct, labels=names, autopct='%1.1f%%', startangle=90)
        ax.set_title('Results (Pie)')
    fig.tight_layout()
    return fig

class VotingSummaryReport(QWidget):
    """Widget: Voting summary report for an election."""
    def __init__(self, parent, election_id):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        summary = voting_manager.get_vote_statistics(election_id) or {}
        results = voting_manager.get_election_results(election_id) or {}
        top = results.get('candidates', [])[:3]
        election_title = results.get('election_title', 'Election')
        text = (
            f"<b>{election_title}</b><br>"
            f"Total Votes: <b>{summary.get('total_votes', 0)}</b><br>"
            f"Eligible Voters: <b>{summary.get('eligible_voters', 0)}</b><br>"
            f"Turnout: <b>{summary.get('turnout_percentage', 0)}%</b><br>"
            f"Top Candidates: " +
            ", ".join(f"{c['candidate_name']} ({c['votes']})" for c in top)
            if top else "No candidates found."
        )
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        self.layout.addWidget(lbl)

class ResultsReport(QWidget):
    """Widget: Election results table, bar and pie chart."""
    def __init__(self, parent, election_id):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        results = voting_manager.get_election_results(election_id) or {}
        candidates = results.get('candidates', [])
        # Table
        table = QTableWidget()
        table.setRowCount(len(candidates))
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(['Candidate', 'Votes', 'Percentage'])
        for i, c in enumerate(candidates):
            table.setItem(i, 0, QTableWidgetItem(str(c['candidate_name'])))
            table.setItem(i, 1, QTableWidgetItem(str(c['votes'])))
            table.setItem(i, 2, QTableWidgetItem(f"{c['percentage']}%"))
        self.layout.addWidget(QLabel("<b>Results Table</b>"))
        self.layout.addWidget(table)
        # Bar Chart
        if candidates:
            bar_fig = build_bar_results_figure(results)
            self.layout.addWidget(FigureCanvas(bar_fig))
            # Pie Chart
            pie_fig = build_pie_results_figure(results)
            self.layout.addWidget(FigureCanvas(pie_fig))

class StatisticalAnalysisReport(QWidget):
    """Widget: Statistical analysis - line chart of vote % over time."""
    def __init__(self, parent, election_id):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        data = voting_manager.get_election_time_series(election_id)
        labels = data.get('labels', [])
        series = data.get('series', [])
        if not labels or not series:
            self.layout.addWidget(QLabel("No voting time series data available."))
            return
        fig = build_line_percentage_figure(data)
        self.layout.addWidget(FigureCanvas(fig))
'''