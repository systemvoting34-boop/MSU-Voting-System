"""
Database connection and management module for MSU Voting System.
Handles MySQL connections, prepared statements, and transaction management.
"""

import mysql.connector
from mysql.connector import Error
import os
from dotenv import load_dotenv
import logging
from contextlib import contextmanager

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManager:
    """Manages database connections and operations."""
    
    def __init__(self):
        self.config = {
            'host': os.getenv('DATABASE_HOST', 'localhost'),
            'port': int(os.getenv('DATABASE_PORT', 3306)),
            'database': os.getenv('DATABASE_NAME', 'msu_voting'),
            'user': os.getenv('DATABASE_USER', 'root'),
            'password': os.getenv('DATABASE_PASSWORD', 'password'),
            'autocommit': False,
            'charset': 'utf8mb4',
            'use_unicode': True
        }
        self._connection = None
    
    def get_connection(self):
        """Get a database connection."""
        try:
            if self._connection is None or not self._connection.is_connected():
                self._connection = mysql.connector.connect(**self.config)
                logger.info("Database connection established")
            return self._connection
        except Error as e:
            logger.error(f"Error connecting to database: {e}")
            raise
    
    def close_connection(self):
        """Close the database connection."""
        if self._connection and self._connection.is_connected():
            self._connection.close()
            logger.info("Database connection closed")
    
    @contextmanager
    def get_cursor(self, dictionary=True):
        """Context manager for database cursor."""
        connection = self.get_connection()
        cursor = connection.cursor(dictionary=dictionary)
        try:
            yield cursor
        except Error as e:
            connection.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            cursor.close()
    
    def execute_query(self, query, params=None, fetch_one=False, fetch_all=False):
        """Execute a query with prepared statements."""
        try:
            with self.get_cursor() as cursor:
                cursor.execute(query, params or ())
                
                if fetch_one:
                    return cursor.fetchone()
                elif fetch_all:
                    return cursor.fetchall()
                else:
                    self.get_connection().commit()
                    return cursor.rowcount
        except Error as e:
            logger.error(f"Query execution error: {e}")
            raise
    
    def execute_many(self, query, params_list):
        """Execute multiple queries with the same statement."""
        try:
            with self.get_cursor() as cursor:
                cursor.executemany(query, params_list)
                self.get_connection().commit()
                return cursor.rowcount
        except Error as e:
            logger.error(f"Batch execution error: {e}")
            raise
    
    def test_connection(self):
        """Test database connection."""
        try:
            connection = self.get_connection()
            if connection.is_connected():
                cursor = connection.cursor()
                cursor.execute("SELECT 1")
                result = cursor.fetchone()
                cursor.close()
                return result[0] == 1
        except Error as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    def init_database(self):
        """Initialize database with schema if needed."""
        try:
            # Check if tables exist
            with self.get_cursor() as cursor:
                cursor.execute("SHOW TABLES")
                tables = cursor.fetchall()
                
                if not tables:
                    logger.info("Database is empty, initializing schema...")
                    # Read and execute schema file
                    schema_path = os.path.join(os.path.dirname(__file__), 'database', 'schema.sql')
                    if os.path.exists(schema_path):
                        with open(schema_path, 'r') as file:
                            schema = file.read()
                            # Split and execute each statement
                            statements = schema.split(';')
                            for statement in statements:
                                if statement.strip():
                                    cursor.execute(statement)
                        self.get_connection().commit()
                        logger.info("Database schema initialized successfully")
                    else:
                        logger.warning("Schema file not found")
                else:
                    logger.info(f"Database already initialized with {len(tables)} tables")
        except Error as e:
            logger.error(f"Database initialization error: {e}")
            raise

# Global database manager instance
db_manager = DatabaseManager()

def get_db():
    """Get the global database manager instance."""
    return db_manager

def init_db():
    """Initialize the database."""
    db_manager.init_database()

def test_db_connection():
    """Test database connection."""
    return db_manager.test_connection()

# Utility functions for common database operations
def insert_record(table, data):
    """Insert a record into a table."""
    columns = ', '.join(data.keys())
    placeholders = ', '.join(['%s'] * len(data))
    query = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"
    return db_manager.execute_query(query, list(data.values()))

def update_record(table, data, where_clause, where_params):
    """Update records in a table."""
    set_clause = ', '.join([f"{k} = %s" for k in data.keys()])
    query = f"UPDATE {table} SET {set_clause} WHERE {where_clause}"
    params = list(data.values()) + list(where_params)
    return db_manager.execute_query(query, params)

def delete_record(table, where_clause, where_params):
    """Delete records from a table."""
    query = f"DELETE FROM {table} WHERE {where_clause}"
    return db_manager.execute_query(query, where_params)

def select_records(table, columns="*", where_clause=None, where_params=None, order_by=None, limit=None):
    """Select records from a table."""
    query = f"SELECT {columns} FROM {table}"
    params = []
    
    if where_clause:
        query += f" WHERE {where_clause}"
        params.extend(where_params or [])
    
    if order_by:
        query += f" ORDER BY {order_by}"
    
    if limit:
        query += f" LIMIT {limit}"
    
    return db_manager.execute_query(query, params, fetch_all=True)

if __name__ == "__main__":
    # Test database connection
    if test_db_connection():
        print("Database connection successful!")
        init_db()
    else:
        print("Database connection failed!")