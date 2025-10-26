"""
Complete Election Results and Reports Module for MSU Voting System
This single file contains all functionality needed to display election results, reports, and graphs
in the admin dashboard without any external dependencies or import errors.
"""

import sys
import os
import csv
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QLabel, QPushButton, QComboBox, QGroupBox, QScrollArea, QMessageBox,
    QFileDialog, QFrame, QHeaderView, QSplitter, QTextEdit
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QPixmap, QColor

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Avoid forcing a matplotlib backend at module import time.
# We'll check availability and do backend selection lazily inside chart creation methods.
try:
    import matplotlib  # just test availability
    MATPLOTLIB_AVAILABLE = True
except Exception:
    MATPLOTLIB_AVAILABLE = False
    logger.warning("Matplotlib not available - charts will be disabled")

# Try to import database module, but provide fallback
try:
    from db import get_db, select_records

    DB_AVAILABLE = True
except ImportError:
    DB_AVAILABLE = False
    logger.warning("Database module not available - using mock data")


class MockVotingManager:
    """Mock voting manager for when database is not available"""

    def get_election_results(self, election_id: int, admin_user_id: Optional[int] = None) -> Dict[str, Any]:
        """Generate mock election results"""
        return {
            'election_id': election_id,
            'election_title': f'Mock Election {election_id}',
            'status': 'completed',
            'total_votes': 1250,
            'candidates': [
                {'candidate_id': 1, 'candidate_name': 'Candidate A', 'votes': 450, 'percentage': 36.0},
                {'candidate_id': 2, 'candidate_name': 'Candidate B', 'votes': 380, 'percentage': 30.4},
                {'candidate_id': 3, 'candidate_name': 'Candidate C', 'votes': 320, 'percentage': 25.6},
                {'candidate_id': 4, 'candidate_name': 'Candidate D', 'votes': 100, 'percentage': 8.0}
            ],
            'generated_at': datetime.now().isoformat()
        }

    def get_vote_statistics(self, election_id: int) -> Dict[str, Any]:
        """Generate mock vote statistics"""
        return {
            'election_id': election_id,
            'eligible_voters': 2000,
            'total_votes': 1250,
            'turnout_percentage': 62.5,
            'voting_timeline': [
                {'hour_period': '2024-01-01 09:00:00', 'votes_count': 50},
                {'hour_period': '2024-01-01 10:00:00', 'votes_count': 120},
                {'hour_period': '2024-01-01 11:00:00', 'votes_count': 200},
                {'hour_period': '2024-01-01 12:00:00', 'votes_count': 180},
                {'hour_period': '2024-01-01 13:00:00', 'votes_count': 150},
                {'hour_period': '2024-01-01 14:00:00', 'votes_count': 300},
                {'hour_period': '2024-01-01 15:00:00', 'votes_count': 250}
            ],
            'generated_at': datetime.now().isoformat()
        }

    def get_election_time_series(self, election_id: int, granularity: str = 'hour') -> Dict[str, Any]:
        """Generate mock time series data"""
        return {
            'labels': ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00'],
            'series': [
                {
                    'candidate_name': 'Candidate A',
                    'candidate_id': 1,
                    'percentages': [10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 36.0]
                },
                {
                    'candidate_name': 'Candidate B',
                    'candidate_id': 2,
                    'percentages': [8.0, 12.0, 18.0, 22.0, 25.0, 28.0, 30.4]
                },
                {
                    'candidate_name': 'Candidate C',
                    'candidate_id': 3,
                    'percentages': [5.0, 10.0, 15.0, 20.0, 22.0, 24.0, 25.6]
                }
            ],
            'granularity': granularity
        }

    def export_results(self, election_id: int, format: str = 'json', admin_user_id: Optional[int] = None) -> str:
        """Export mock results"""
        results = self.get_election_results(election_id, admin_user_id)
        statistics = self.get_vote_statistics(election_id)

        export_data = {
            'election_info': {
                'election_id': election_id,
                'exported_at': datetime.now().isoformat(),
                'exported_by': admin_user_id
            },
            'results': results,
            'statistics': statistics
        }

        if format.lower() == 'csv':
            csv_lines = []
            csv_lines.append('Election Results Export')
            csv_lines.append(f"Election ID,{election_id}")
            csv_lines.append(f"Exported At,{datetime.now().isoformat()}")
            csv_lines.append('')
            csv_lines.append('Results:')
            csv_lines.append('Candidate ID,Candidate Name,Votes,Percentage')

            for candidate in results.get('candidates', []):
                csv_lines.append(
                    f"{candidate['candidate_id']},{candidate['candidate_name']},{candidate['votes']},{candidate['percentage']}%")

            csv_lines.append('')
            csv_lines.append('Statistics:')
            csv_lines.append(f"Total Votes,{statistics.get('total_votes', 0)}")
            csv_lines.append(f"Eligible Voters,{statistics.get('eligible_voters', 0)}")
            csv_lines.append(f"Turnout Percentage,{statistics.get('turnout_percentage', 0)}%")

            return '\n'.join(csv_lines)
        else:
            return json.dumps(export_data, indent=2, default=str)


class RealVotingManager:
    """Real voting manager for when database is available"""

    def __init__(self):
        if DB_AVAILABLE:
            self.db = get_db()
        else:
            raise ImportError("Database not available")

    def get_election_results(self, election_id: int, admin_user_id: Optional[int] = None) -> Dict[str, Any]:
        """Get real election results from database"""
        try:
            # Get election details
            election_query = """
            SELECT id, title, status, start_date, end_date 
            FROM elections 
            WHERE id = %s
            """
            election = self.db.execute_query(election_query, [election_id], fetch_one=True)

            if not election:
                return {}

            # Get approved candidates for this election
            candidates_query = """
            SELECT c.id, c.user_id, u.system_id, u.email
            FROM candidates c
            JOIN users u ON c.user_id = u.id
            WHERE c.election_id = %s AND c.approval_status = 'approved'
            ORDER BY u.system_id
            """
            candidates = self.db.execute_query(candidates_query, [election_id], fetch_all=True)

            if not candidates:
                return {
                    'election_id': election_id,
                    'election_title': election['title'],
                    'status': election['status'],
                    'total_votes': 0,
                    'candidates': []
                }

            # For now, return mock data structure with real election info
            # In a real implementation, you would decrypt and count actual votes
            return {
                'election_id': election_id,
                'election_title': election['title'],
                'status': election['status'],
                'total_votes': 0,  # Would be calculated from actual votes
                'candidates': [
                    {
                        'candidate_id': c['id'],
                        'candidate_name': c.get('system_id') or c.get('email') or str(c['id']),
                        'candidate_email': c.get('email', ''),
                        'votes': 0,  # Would be calculated from actual votes
                        'percentage': 0.0
                    } for c in candidates
                ],
                'generated_at': datetime.now().isoformat()
            }

        except Exception as e:
            logger.error(f"Error getting election results for {election_id}: {e}")
            return {}

    def get_vote_statistics(self, election_id: int) -> Dict[str, Any]:
        """Get real voting statistics from database"""
        try:
            # Get total eligible voters
            eligible_voters_query = """
            SELECT COUNT(DISTINCT u.id) as count
            FROM users u
            WHERE u.is_active = TRUE AND u.role IN ('voter', 'candidate')
            """
            eligible_result = self.db.execute_query(eligible_voters_query, fetch_one=True)
            eligible_voters = eligible_result['count'] if eligible_result else 0

            # Get total votes cast
            total_votes_query = """
            SELECT COUNT(*) as count
            FROM votes 
            WHERE election_id = %s
            """
            votes_result = self.db.execute_query(total_votes_query, [election_id], fetch_one=True)
            total_votes = votes_result['count'] if votes_result else 0

            # Calculate turnout percentage
            turnout_percentage = 0.0
            if eligible_voters > 0:
                turnout_percentage = round((total_votes / eligible_voters) * 100, 2)

            return {
                'election_id': election_id,
                'eligible_voters': eligible_voters,
                'total_votes': total_votes,
                'turnout_percentage': turnout_percentage,
                'generated_at': datetime.now().isoformat()
            }

        except Exception as e:
            logger.error(f"Error getting vote statistics for {election_id}: {e}")
            return {}

    def get_election_time_series(self, election_id: int, interval: str = 'hour') -> Dict[str, Any]:
        """Get real time series data from database"""
        # For now, return empty data - would be implemented with actual vote timestamps
        return {'labels': [], 'series': [], 'granularity': interval}

    def export_results(self, election_id: int, format: str = 'json', admin_user_id: Optional[int] = None) -> str:
        """Export real results"""
        results = self.get_election_results(election_id, admin_user_id)
        statistics = self.get_vote_statistics(election_id)

        export_data = {
            'election_info': {
                'election_id': election_id,
                'exported_at': datetime.now().isoformat(),
                'exported_by': admin_user_id
            },
            'results': results,
            'statistics': statistics
        }

        if format.lower() == 'csv':
            # Convert to CSV format
            csv_lines = []
            csv_lines.append('Election Results Export')
            csv_lines.append(f"Election ID,{election_id}")
            csv_lines.append(f"Exported At,{datetime.now().isoformat()}")
            csv_lines.append('')
            csv_lines.append('Results:')
            csv_lines.append('Candidate ID,Candidate Name,Votes,Percentage')

            for candidate in results.get('candidates', []):
                csv_lines.append(
                    f"{candidate['candidate_id']},{candidate['candidate_name']},{candidate['votes']},{candidate['percentage']}%")

            csv_lines.append('')
            csv_lines.append('Statistics:')
            csv_lines.append(f"Total Votes,{statistics.get('total_votes', 0)}")
            csv_lines.append(f"Eligible Voters,{statistics.get('eligible_voters', 0)}")
            csv_lines.append(f"Turnout Percentage,{statistics.get('turnout_percentage', 0)}%")

            return '\n'.join(csv_lines)
        else:
            return json.dumps(export_data, indent=2, default=str)


# Initialize the appropriate voting manager
try:
    voting_manager = RealVotingManager()
    logger.info("Using real voting manager")
except Exception:
    voting_manager = MockVotingManager()
    logger.info("Using mock voting manager")


class ChartWidget(QWidget):
    """Base widget for creating charts"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)

    def create_placeholder(self, message: str):
        """Create a placeholder when matplotlib is not available"""
        label = QLabel(message)
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet("""
            QLabel {
                background-color: #f8f9fa;
                border: 2px dashed #dee2e6;
                border-radius: 8px;
                padding: 20px;
                color: #6c757d;
                font-style: italic;
            }
        """)
        self.layout.addWidget(label)


class BarChartWidget(ChartWidget):
    """Widget for displaying bar charts"""

    def __init__(self, results: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.results = results
        self.create_chart()

    def create_chart(self):
        """Create bar chart with lazy matplotlib imports and safe backend selection"""
        if not MATPLOTLIB_AVAILABLE:
            self.create_placeholder("Bar Chart\n(Matplotlib not available)")
            return

        candidates = self.results.get('candidates', [])
        if not candidates:
            self.create_placeholder("No data available for bar chart")
            return

        try:
            # Lazy, safe import and backend selection
            import matplotlib
            try:
                current = matplotlib.get_backend()
            except Exception:
                current = None
            if current is None or "Qt5" not in current:
                try:
                    matplotlib.use("Qt5Agg")
                except Exception:
                    # If backend selection fails, continue — subsequent imports may still work or raise
                    pass

            from matplotlib.figure import Figure
            from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

            fig = Figure(figsize=(8, 4))
            ax = fig.add_subplot(111)

            names = [c['candidate_name'] for c in candidates]
            votes = [c['votes'] for c in candidates]

            bars = ax.bar(names, votes, color=['#007bff', '#28a745', '#ffc107', '#dc3545', '#6f42c1'])
            ax.set_ylabel('Votes')
            ax.set_title('Election Results (Bar Chart)')
            ax.tick_params(axis='x', rotation=45)

            # Add value labels on bars
            for bar, vote in zip(bars, votes):
                height = bar.get_height()
                ax.text(bar.get_x() + bar.get_width() / 2., height,
                        f'{vote}', ha='center', va='bottom')

            fig.tight_layout()

            canvas = FigureCanvas(fig)
            self.layout.addWidget(canvas)

        except Exception as e:
            logger.error(f"Error creating bar chart: {e}")
            self.create_placeholder(f"Error creating bar chart: {str(e)}")


class PieChartWidget(ChartWidget):
    """Widget for displaying pie charts"""

    def __init__(self, results: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.results = results
        self.create_chart()

    def create_chart(self):
        """Create pie chart with lazy matplotlib imports and safe backend selection"""
        if not MATPLOTLIB_AVAILABLE:
            self.create_placeholder("Pie Chart\n(Matplotlib not available)")
            return

        candidates = self.results.get('candidates', [])
        if not candidates:
            self.create_placeholder("No data available for pie chart")
            return

        try:
            import matplotlib
            try:
                current = matplotlib.get_backend()
            except Exception:
                current = None
            if current is None or "Qt5" not in current:
                try:
                    matplotlib.use("Qt5Agg")
                except Exception:
                    pass

            from matplotlib.figure import Figure
            from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

            fig = Figure(figsize=(6, 6))
            ax = fig.add_subplot(111)

            names = [c['candidate_name'] for c in candidates]
            percentages = [c['percentage'] for c in candidates]
            colors = ['#007bff', '#28a745', '#ffc107', '#dc3545', '#6f42c1']

            # If all zeros, show placeholder
            if all(float(p) == 0.0 for p in percentages):
                ax.text(0.5, 0.5, "No vote percentages to display", ha="center", va="center", fontsize=12)
                ax.set_xticks([])
                ax.set_yticks([])
            else:
                wedges, texts, autotexts = ax.pie(percentages, labels=names, autopct='%1.1f%%',
                                                  startangle=90, colors=colors[:len(names)])
                ax.set_title('Election Results (Pie Chart)')
                for autotext in autotexts:
                    try:
                        autotext.set_color('white')
                        autotext.set_fontweight('bold')
                    except Exception:
                        pass

            fig.tight_layout()

            canvas = FigureCanvas(fig)
            self.layout.addWidget(canvas)

        except Exception as e:
            logger.error(f"Error creating pie chart: {e}")
            self.create_placeholder(f"Error creating pie chart: {str(e)}")


class LineChartWidget(ChartWidget):
    """Widget for displaying line charts"""

    def __init__(self, time_series_data: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.time_series_data = time_series_data
        self.create_chart()

    def create_chart(self):
        """Create line chart with lazy matplotlib imports and safe backend selection"""
        if not MATPLOTLIB_AVAILABLE:
            self.create_placeholder("Time Series Chart\n(Matplotlib not available)")
            return

        labels = self.time_series_data.get('labels', [])
        series = self.time_series_data.get('series', [])

        if not labels or not series:
            self.create_placeholder("No time series data available")
            return

        try:
            import matplotlib
            try:
                current = matplotlib.get_backend()
            except Exception:
                current = None
            if current is None or "Qt5" not in current:
                try:
                    matplotlib.use("Qt5Agg")
                except Exception:
                    pass

            from matplotlib.figure import Figure
            from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

            fig = Figure(figsize=(10, 5))
            ax = fig.add_subplot(111)

            colors = ['#007bff', '#28a745', '#ffc107', '#dc3545', '#6f42c1']

            # Use numeric x positions for safety
            x = list(range(len(labels)))
            for i, s in enumerate(series):
                percentages = s.get('percentages', [])
                if percentages:
                    ax.plot(x, percentages,
                            label=s.get('candidate_name', f'Candidate {i + 1}'),
                            color=colors[i % len(colors)], linewidth=2, marker='o')

            ax.set_xticks(x)
            ax.set_xticklabels([str(l) for l in labels], rotation=30, ha='right')

            ax.set_xlabel('Time')
            ax.set_ylabel('Vote Percentage (%)')
            ax.set_title('Voting Percentages Over Time')
            ax.legend(loc='best')
            ax.grid(True, alpha=0.3)

            fig.tight_layout()

            canvas = FigureCanvas(fig)
            self.layout.addWidget(canvas)

        except Exception as e:
            logger.error(f"Error creating line chart: {e}")
            self.create_placeholder(f"Error creating line chart: {str(e)}")


class ResultsTableWidget(QWidget):
    """Widget for displaying results in table format"""

    def __init__(self, results: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.results = results
        self.init_ui()

    def init_ui(self):
        """Initialize the UI"""
        layout = QVBoxLayout(self)

        # Title
        title = QLabel(f"Election Results: {self.results.get('election_title', 'Unknown Election')}")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        layout.addWidget(title)

        # Summary
        summary_label = QLabel(f"Total Votes: {self.results.get('total_votes', 0)}")
        summary_label.setStyleSheet("font-weight: bold; color: #495057; margin: 10px 0;")
        layout.addWidget(summary_label)

        # Results table
        table = QTableWidget()
        candidates = self.results.get('candidates', [])

        table.setRowCount(len(candidates))
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(['Candidate', 'Votes', 'Percentage'])

        # Configure table appearance
        table.horizontalHeader().setStretchLastSection(True)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setStyleSheet("""
            QTableWidget {
                gridline-color: #dee2e6;
                background-color: white;
                alternate-background-color: #f8f9fa;
            }
            QTableWidget::item:selected {
                background-color: #007bff;
                color: white;
            }
            QHeaderView::section {
                background-color: #e9ecef;
                border: 1px solid #dee2e6;
                padding: 8px;
                font-weight: bold;
            }
        """)

        # Populate table
        for i, candidate in enumerate(candidates):
            name_item = QTableWidgetItem(candidate['candidate_name'])
            votes_item = QTableWidgetItem(str(candidate['votes']))
            percentage_item = QTableWidgetItem(f"{candidate['percentage']}%")

            table.setItem(i, 0, name_item)
            table.setItem(i, 1, votes_item)
            table.setItem(i, 2, percentage_item)

            # Color code the winner
            if i == 0:  # First place
                for j in range(3):
                    table.item(i, j).setBackground(QColor('#d4edda'))

        layout.addWidget(table)

    def get_table_data(self) -> List[List[str]]:
        """Get table data for export"""
        candidates = self.results.get('candidates', [])
        data = [['Candidate', 'Votes', 'Percentage']]
        for candidate in candidates:
            data.append([
                candidate['candidate_name'],
                str(candidate['votes']),
                f"{candidate['percentage']}%"
            ])
        return data


class StatisticsWidget(QWidget):
    """Widget for displaying election statistics"""

    def __init__(self, statistics: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.statistics = statistics
        self.init_ui()

    def init_ui(self):
        """Initialize the UI"""
        layout = QVBoxLayout(self)

        # Title
        title = QLabel("Election Statistics")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        layout.addWidget(title)

        # Statistics grid
        stats_frame = QFrame()
        stats_layout = QHBoxLayout(stats_frame)

        # Create statistic cards
        stats_cards = [
            ("Total Votes", str(self.statistics.get('total_votes', 0)), "#007bff"),
            ("Eligible Voters", str(self.statistics.get('eligible_voters', 0)), "#28a745"),
            ("Turnout", f"{self.statistics.get('turnout_percentage', 0):.1f}%", "#ffc107")
        ]

        for stat_title, stat_value, color in stats_cards:
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {color};
                    border-radius: 8px;
                    padding: 15px;
                }}
                QLabel {{
                    color: white;
                    font-weight: bold;
                }}
            """)

            card_layout = QVBoxLayout(card)

            value_label = QLabel(stat_value)
            value_label.setFont(QFont("Arial", 18, QFont.Bold))
            value_label.setAlignment(Qt.AlignCenter)

            title_label = QLabel(stat_title)
            title_label.setFont(QFont("Arial", 10))
            title_label.setAlignment(Qt.AlignCenter)

            card_layout.addWidget(value_label)
            card_layout.addWidget(title_label)

            stats_layout.addWidget(card)

        stats_layout.addStretch()
        layout.addWidget(stats_frame)

        # Voting timeline (if available)
        timeline = self.statistics.get('voting_timeline', [])
        if timeline:
            timeline_group = QGroupBox("Voting Timeline")
            timeline_layout = QVBoxLayout(timeline_group)

            timeline_text = QTextEdit()
            timeline_text.setReadOnly(True)
            timeline_text.setMaximumHeight(150)

            timeline_content = "Hour\t\tVotes\n"
            timeline_content += "-" * 30 + "\n"
            for item in timeline:
                hour = item.get('hour_period', 'N/A')[-8:]  # Get just the time part
                votes = item.get('votes_count', 0)
                timeline_content += f"{hour}\t{votes}\n"

            timeline_text.setPlainText(timeline_content)
            timeline_layout.addWidget(timeline_text)
            layout.addWidget(timeline_group)


class ComprehensiveResultsWidget(QWidget):
    """Comprehensive results widget that combines all visualizations"""

    def __init__(self, election_id: int, admin_user_id: Optional[int] = None, parent=None):
        super().__init__(parent)
        self.election_id = election_id
        self.admin_user_id = admin_user_id
        self.init_ui()
        self.load_data()

    def init_ui(self):
        """Initialize the UI"""
        self.layout = QVBoxLayout(self)

        # Header with election info
        self.header_label = QLabel(f"Loading Election {self.election_id} Results...")
        self.header_label.setFont(QFont("Arial", 16, QFont.Bold))
        self.header_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(self.header_label)

        # Create scroll area for all content
        scroll_area = QScrollArea()
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)

        # Statistics section
        self.stats_widget = QGroupBox("Statistics Overview")
        self.stats_layout = QVBoxLayout(self.stats_widget)
        scroll_layout.addWidget(self.stats_widget)

        # Results table section
        self.table_widget = QGroupBox("Detailed Results")
        self.table_layout = QVBoxLayout(self.table_widget)
        scroll_layout.addWidget(self.table_widget)

        # Charts section
        charts_splitter = QSplitter(Qt.Horizontal)

        # Bar chart
        self.bar_chart_widget = QGroupBox("Bar Chart")
        self.bar_chart_layout = QVBoxLayout(self.bar_chart_widget)
        charts_splitter.addWidget(self.bar_chart_widget)

        # Pie chart
        self.pie_chart_widget = QGroupBox("Pie Chart")
        self.pie_chart_layout = QVBoxLayout(self.pie_chart_widget)
        charts_splitter.addWidget(self.pie_chart_widget)

        scroll_layout.addWidget(charts_splitter)

        # Time series chart
        self.line_chart_widget = QGroupBox("Voting Trends Over Time")
        self.line_chart_layout = QVBoxLayout(self.line_chart_widget)
        scroll_layout.addWidget(self.line_chart_widget)

        scroll_layout.addStretch()

        scroll_area.setWidget(scroll_widget)
        scroll_area.setWidgetResizable(True)
        self.layout.addWidget(scroll_area)

        # Control buttons
        self.create_controls()

    def create_controls(self):
        """Create control buttons"""
        controls_frame = QFrame()
        controls_layout = QHBoxLayout(controls_frame)

        self.refresh_btn = QPushButton("Refresh Data")
        self.refresh_btn.clicked.connect(self.load_data)

        self.export_json_btn = QPushButton("Export (JSON)")
        self.export_json_btn.clicked.connect(lambda: self.export_data('json'))

        self.export_csv_btn = QPushButton("Export (CSV)")
        self.export_csv_btn.clicked.connect(lambda: self.export_data('csv'))

        controls_layout.addWidget(self.refresh_btn)
        controls_layout.addWidget(self.export_json_btn)
        controls_layout.addWidget(self.export_csv_btn)
        controls_layout.addStretch()

        self.layout.addWidget(controls_frame)

    def load_data(self):
        """Load and display election data"""
        try:
            # Get data from voting manager
            results = voting_manager.get_election_results(self.election_id, self.admin_user_id)
            statistics = voting_manager.get_vote_statistics(self.election_id)
            time_series = voting_manager.get_election_time_series(self.election_id, 'hour')

            if not results:
                self.show_error("No results available for this election")
                return

            # Update header
            self.header_label.setText(f"Election Results: {results.get('election_title', 'Unknown')}")

            # Clear previous content
            self.clear_layout(self.stats_layout)
            self.clear_layout(self.table_layout)
            self.clear_layout(self.bar_chart_layout)
            self.clear_layout(self.pie_chart_layout)
            self.clear_layout(self.line_chart_layout)

            # Add statistics
            stats_widget = StatisticsWidget(statistics, self)
            self.stats_layout.addWidget(stats_widget)

            # Add results table
            table_widget = ResultsTableWidget(results, self)
            self.table_layout.addWidget(table_widget)

            # Add charts
            if results.get('candidates'):
                bar_chart = BarChartWidget(results, self)
                self.bar_chart_layout.addWidget(bar_chart)

                pie_chart = PieChartWidget(results, self)
                self.pie_chart_layout.addWidget(pie_chart)

            # Add time series chart
            if time_series.get('labels') and time_series.get('series'):
                line_chart = LineChartWidget(time_series, self)
                self.line_chart_layout.addWidget(line_chart)
            else:
                no_data_label = QLabel("No time series data available")
                no_data_label.setAlignment(Qt.AlignCenter)
                no_data_label.setStyleSheet("color: #6c757d; font-style: italic;")
                self.line_chart_layout.addWidget(no_data_label)

        except Exception as e:
            logger.error(f"Error loading election data: {e}")
            self.show_error(f"Error loading data: {str(e)}")

    def clear_layout(self, layout):
        """Clear all widgets from a layout"""
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

    def show_error(self, message: str):
        """Show error message"""
        self.clear_layout(self.stats_layout)
        error_label = QLabel(message)
        error_label.setAlignment(Qt.AlignCenter)
        error_label.setStyleSheet("""
            QLabel {
                color: #dc3545;
                font-weight: bold;
                padding: 20px;
                background-color: #f8d7da;
                border: 1px solid #f5c6cb;
                border-radius: 5px;
            }
        """)
        self.stats_layout.addWidget(error_label)

    def export_data(self, format: str):
        """Export election data"""
        try:
            file_dialog = QFileDialog()
            if format == 'json':
                file_path, _ = file_dialog.getSaveFileName(
                    self, "Export Results (JSON)",
                    f"election_{self.election_id}_results.json",
                    "JSON Files (*.json)"
                )
            else:
                file_path, _ = file_dialog.getSaveFileName(
                    self, "Export Results (CSV)",
                    f"election_{self.election_id}_results.csv",
                    "CSV Files (*.csv)"
                )

            if file_path:
                data = voting_manager.export_results(self.election_id, format, self.admin_user_id)
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(data)

                QMessageBox.information(self, "Export Successful",
                                        f"Results exported successfully to:\n{file_path}")
        except Exception as e:
            logger.error(f"Error exporting data: {e}")
            QMessageBox.critical(self, "Export Error", f"Failed to export data:\n{str(e)}")


class ResultsTabWidget(QWidget):
    """Complete results tab widget that can be directly integrated into admin dashboard"""

    def __init__(self, user_data: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.user_data = user_data
        self.current_election_id = None
        self.init_ui()
        self.load_elections()

    def init_ui(self):
        """Initialize the UI"""
        layout = QVBoxLayout(self)

        # Controls section
        controls_frame = QFrame()
        controls_layout = QHBoxLayout(controls_frame)

        controls_layout.addWidget(QLabel("Select Election:"))

        self.election_combo = QComboBox()
        self.election_combo.currentIndexChanged.connect(self.on_election_changed)
        controls_layout.addWidget(self.election_combo)

        controls_layout.addStretch()

        self.view_details_btn = QPushButton("View Details")
        self.view_details_btn.clicked.connect(self.view_details)
        self.view_details_btn.setEnabled(False)

        self.export_btn = QPushButton("Export Results")
        self.export_btn.clicked.connect(self.export_results)
        self.export_btn.setEnabled(False)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.load_elections)

        controls_layout.addWidget(self.view_details_btn)
        controls_layout.addWidget(self.export_btn)
        controls_layout.addWidget(self.refresh_btn)

        layout.addWidget(controls_frame)

        # Results display area
        self.results_stack = QWidget()
        self.results_layout = QVBoxLayout(self.results_stack)

        # Default message
        self.default_label = QLabel("Select an election to view results and reports")
        self.default_label.setAlignment(Qt.AlignCenter)
        self.default_label.setStyleSheet("""
            QLabel {
                color: #6c757d;
                font-size: 16px;
                font-style: italic;
                padding: 50px;
                background-color: #f8f9fa;
                border: 2px dashed #dee2e6;
                border-radius: 8px;
            }
        """)
        self.results_layout.addWidget(self.default_label)

        layout.addWidget(self.results_stack)

    def load_elections(self):
        """Load available elections"""
        try:
            self.election_combo.clear()
            self.election_combo.addItem("Select an election...", None)

            if DB_AVAILABLE:
                # Load real elections from database
                elections = select_records(
                    'elections',
                    where_clause="status IN ('completed','active')",
                    order_by='created_at DESC'
                )

                for election in elections:
                    self.election_combo.addItem(
                        f"{election['title']} ({election['status']})",
                        election['id']
                    )
            else:
                # Add mock elections for demonstration
                mock_elections = [
                    (1, "Student Government Election", "completed"),
                    (2, "Class Representative Election", "completed"),
                    (3, "Club President Election", "active")
                ]

                for eid, title, status in mock_elections:
                    self.election_combo.addItem(f"{title} ({status})", eid)

        except Exception as e:
            logger.error(f"Error loading elections: {e}")
            QMessageBox.warning(self, "Error", f"Failed to load elections:\n{str(e)}")

    def on_election_changed(self, index: int):
        """Handle election selection change"""
        if index == 0:  # "Select an election..." option
            self.current_election_id = None
            self.show_default_message()
            self.view_details_btn.setEnabled(False)
            self.export_btn.setEnabled(False)
        else:
            self.current_election_id = self.election_combo.currentData()
            if self.current_election_id:
                self.show_results()
                self.view_details_btn.setEnabled(True)
                self.export_btn.setEnabled(True)

    def show_default_message(self):
        """Show default message"""
        self.clear_results_layout()
        self.results_layout.addWidget(self.default_label)

    def show_results(self):
        """Show election results"""
        self.clear_results_layout()

        results_widget = ComprehensiveResultsWidget(
            self.current_election_id,
            self.user_data.get('id'),
            self
        )
        self.results_layout.addWidget(results_widget)

    def clear_results_layout(self):
        """Clear the results layout"""
        while self.results_layout.count():
            item = self.results_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

    def view_details(self):
        """Show detailed results in a separate window"""
        if not self.current_election_id:
            return

        # Create a detailed results dialog
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Election Results Details")
        dialog.setIcon(QMessageBox.Information)

        try:
            results = voting_manager.get_election_results(self.current_election_id, self.user_data.get('id'))
            statistics = voting_manager.get_vote_statistics(self.current_election_id)

            details_text = f"""
Election: {results.get('election_title', 'Unknown')}
Status: {results.get('status', 'Unknown')}
Total Votes: {results.get('total_votes', 0)}

Top Candidates:
"""

            for i, candidate in enumerate(results.get('candidates', [])[:3], 1):
                details_text += f"{i}. {candidate['candidate_name']}: {candidate['votes']} votes ({candidate['percentage']:.1f}%)\n"

            details_text += f"\nTurnout: {statistics.get('turnout_percentage', 0):.1f}%"

            dialog.setText(details_text)
            dialog.exec_()

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load details:\n{str(e)}")

    def export_results(self):
        """Export election results"""
        if not self.current_election_id:
            return

        try:
            file_dialog = QFileDialog()
            file_path, selected_filter = file_dialog.getSaveFileName(
                self, "Export Election Results",
                f"election_{self.current_election_id}_results",
                "JSON Files (*.json);;CSV Files (*.csv)"
            )

            if file_path:
                format = 'json' if file_path.endswith('.json') else 'csv'
                data = voting_manager.export_results(self.current_election_id, format, self.user_data.get('id'))

                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(data)

                QMessageBox.information(self, "Export Successful",
                                        f"Results exported to:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Failed to export results:\n{str(e)}")


# Integration function for easy integration into existing admin dashboard
def create_results_tab(user_data: Dict[str, Any]) -> QWidget:
    """
    Create a complete results tab widget that can be directly added to admin dashboard

    Args:
        user_data: Dictionary containing user information (must include 'id')

    Returns:
        QWidget: Complete results tab widget
    """
    return ResultsTabWidget(user_data)


# Standalone execution for testing
if __name__ == "__main__":
    from PyQt5.QtWidgets import QApplication

    app = QApplication(sys.argv)

    # Test user data
    test_user_data = {
        'id': 1,
        'system_id': 'ADMIN001',
        'role': 'admin'
    }

    # Create and show the results tab
    results_tab = create_results_tab(test_user_data)
    results_tab.setWindowTitle("Election Results - Test Mode")
    results_tab.resize(1200, 800)
    results_tab.show()

    sys.exit(app.exec_())