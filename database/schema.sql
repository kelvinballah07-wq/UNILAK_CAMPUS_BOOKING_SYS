-- MySQL schema for the Online Booking and Usage Tracking System
-- Generated from the SQLAlchemy models (backend/app/models.py).
-- The app creates these tables itself with `flask init-db` or `flask seed`;
-- this file is for reference and for the dissertation appendix.

CREATE DATABASE IF NOT EXISTS booking_system CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE booking_system;

CREATE TABLE opening_hours (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	area ENUM('library','laboratory') NOT NULL, 
	weekday INTEGER NOT NULL, 
	opens TIME, 
	closes TIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_opening_hours_area_day UNIQUE (area, weekday)
);

CREATE TABLE resources (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(120) NOT NULL, 
	area ENUM('library','laboratory') NOT NULL, 
	resource_type ENUM('room','computer','equipment','book') NOT NULL, 
	location VARCHAR(120), 
	description TEXT, 
	is_equipment BOOL NOT NULL, 
	requires_approval BOOL NOT NULL, 
	max_hours INTEGER NOT NULL, 
	status ENUM('available','flagged','retired') NOT NULL, 
	qr_token VARCHAR(64) NOT NULL, 
	max_uses_before_service INTEGER NOT NULL, 
	service_interval_days INTEGER NOT NULL, 
	uses_since_service INTEGER NOT NULL, 
	last_service_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (qr_token)
);

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	full_name VARCHAR(120) NOT NULL, 
	email VARCHAR(120) NOT NULL, 
	password_hash VARCHAR(256) NOT NULL, 
	`role` ENUM('student','staff','admin') NOT NULL, 
	reg_number VARCHAR(30), 
	reliability_score INTEGER NOT NULL, 
	department ENUM('library','laboratory'), 
	email_reminders BOOL NOT NULL, 
	suspended_until DATETIME, 
	email_verified BOOL NOT NULL, 
	email_verified_at DATETIME, 
	photo_key VARCHAR(40), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE bookings (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	resource_id INTEGER NOT NULL, 
	start_time DATETIME NOT NULL, 
	end_time DATETIME NOT NULL, 
	purpose VARCHAR(255), 
	status ENUM('pending','approved','rejected','cancelled','checked_out','completed','no_show') NOT NULL, 
	decided_by INTEGER, 
	decided_at DATETIME, 
	decision_note TEXT, 
	overdue_notified BOOL NOT NULL, 
	start_reminder_sent BOOL NOT NULL, 
	due_reminder_sent BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(resource_id) REFERENCES resources (id), 
	FOREIGN KEY(decided_by) REFERENCES users (id)
);

CREATE TABLE closures (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	area ENUM('library','laboratory'), 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	reason VARCHAR(120) NOT NULL, 
	created_by INTEGER, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
);

CREATE TABLE maintenance_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	resource_id INTEGER NOT NULL, 
	reason ENUM('usage_count','time_interval','manual','damage') NOT NULL, 
	flagged_at DATETIME NOT NULL, 
	uses_at_flag INTEGER NOT NULL, 
	cleared_at DATETIME, 
	cleared_by INTEGER, 
	notes TEXT, 
	downtime_minutes INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(resource_id) REFERENCES resources (id), 
	FOREIGN KEY(cleared_by) REFERENCES users (id)
);

CREATE TABLE notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	message VARCHAR(255) NOT NULL, 
	kind VARCHAR(30) NOT NULL, 
	feedback TEXT, 
	link VARCHAR(255), 
	sender_id INTEGER, 
	is_read BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(sender_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE profile_photos (
	user_id INTEGER NOT NULL, 
	mime_type VARCHAR(20) NOT NULL, 
	data MEDIUMBLOB NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE waitlist_entries (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	resource_id INTEGER NOT NULL, 
	start_time DATETIME NOT NULL, 
	end_time DATETIME NOT NULL, 
	status ENUM('waiting','notified','booked','cancelled','expired') NOT NULL, 
	created_at DATETIME NOT NULL, 
	notified_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(resource_id) REFERENCES resources (id)
);

CREATE TABLE score_events (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	booking_id INTEGER, 
	`change` INTEGER NOT NULL, 
	reason VARCHAR(255) NOT NULL, 
	score_after INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id)
);

CREATE TABLE usage_logs (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	booking_id INTEGER NOT NULL, 
	checked_out_at DATETIME NOT NULL, 
	checked_out_by INTEGER NOT NULL, 
	returned_at DATETIME, 
	returned_to INTEGER, 
	minutes_late INTEGER NOT NULL, 
	return_condition ENUM('ok','damaged','missing_parts'), 
	return_note TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (booking_id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	FOREIGN KEY(checked_out_by) REFERENCES users (id), 
	FOREIGN KEY(returned_to) REFERENCES users (id)
);
