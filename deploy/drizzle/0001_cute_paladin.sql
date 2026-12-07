CREATE TABLE `market_entities` (
	`kind` text NOT NULL,
	`key` text NOT NULL,
	`payload` text NOT NULL,
	`symbol` text,
	`name` text,
	`exchange` text,
	`category` text,
	`updated_ms` integer NOT NULL
);
--> statement-breakpoint
CREATE UNIQUE INDEX `market_entity_key` ON `market_entities` (`kind`,`key`);--> statement-breakpoint
CREATE INDEX `market_directory` ON `market_entities` (`kind`,`category`,`exchange`);--> statement-breakpoint
CREATE INDEX `market_symbol` ON `market_entities` (`symbol`);--> statement-breakpoint
CREATE TABLE `market_jobs` (
	`id` text PRIMARY KEY NOT NULL,
	`status` text NOT NULL,
	`request` text NOT NULL,
	`payload` text NOT NULL,
	`created_ms` integer NOT NULL,
	`updated_ms` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `market_job_status` ON `market_jobs` (`status`,`created_ms`);