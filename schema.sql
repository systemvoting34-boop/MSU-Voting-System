-- MSU Voting System Database Schema

CREATE DATABASE IF NOT EXISTS msu_voting;
USE msu_voting;

-- Users table for authentication and role management
CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    system_id VARCHAR(10) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'candidate', 'voter') NOT NULL,
    security_question VARCHAR(255),
    security_answer_hash VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- Elections table
CREATE TABLE elections (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    start_date DATETIME NOT NULL,
    end_date DATETIME NOT NULL,
    status ENUM('draft', 'active', 'completed', 'cancelled') DEFAULT 'draft',
    created_by INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- Candidates table
CREATE TABLE candidates (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    election_id INT NOT NULL,
    manifesto TEXT,
    photo_path VARCHAR(255),
    approval_status ENUM('pending', 'approved', 'rejected') DEFAULT 'pending',
    approved_by INT,
    approved_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (election_id) REFERENCES elections(id),
    FOREIGN KEY (approved_by) REFERENCES users(id),
    UNIQUE KEY unique_candidate_election (user_id, election_id)
);

-- Votes table with encryption
CREATE TABLE votes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    election_id INT NOT NULL,
    encrypted_vote BLOB NOT NULL,
    vote_hash VARCHAR(255) NOT NULL, -- Hash for integrity verification
    voter_hash VARCHAR(255) NOT NULL, -- Anonymized voter identifier
    confirmation_token VARCHAR(255) UNIQUE NOT NULL,
    cast_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (election_id) REFERENCES elections(id),
    UNIQUE KEY unique_voter_election (voter_hash, election_id)
);

-- Audit logs for security and compliance
CREATE TABLE audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50),
    resource_id INT,
    details JSON,
    ip_address VARCHAR(45),
    user_agent TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Create indexes for performance
CREATE INDEX idx_users_system_id ON users(system_id);
CREATE INDEX idx_users_role ON users(role);
CREATE INDEX idx_elections_status ON elections(status);
CREATE INDEX idx_candidates_election ON candidates(election_id);
CREATE INDEX idx_candidates_status ON candidates(approval_status);
CREATE INDEX idx_votes_election ON votes(election_id);
CREATE INDEX idx_audit_logs_user ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_timestamp ON audit_logs(timestamp);

-- Insert default admin user (password: admin123)
INSERT INTO users (system_id, email, password_hash, role, security_question, security_answer_hash) 
VALUES (
    'R2024001A', 
    'admin@msu.edu', 
    '$2b$12$2foFufXOVA5fdRd2rnqeE.FvKFBAksgAZ07wyTtjVFRLSvYNC/9dS', -- bcrypt hash of 'admin123'
    'admin',
    'What is your favorite color?',
    '$2b$12$ZRA67Wmag6lDh/FhOXydPuw/Tl2cVifsD3wXO.vSOf1iqp8xFAJo' -- bcrypt hash of 'blue'
);

-- Optional: Feedback table for user/system improvement insights
CREATE TABLE IF NOT EXISTS feedback (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    category VARCHAR(50) NULL,
    message TEXT NOT NULL,
    rating TINYINT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE INDEX idx_feedback_user ON feedback(user_id);
CREATE INDEX idx_feedback_created ON feedback(created_at);

