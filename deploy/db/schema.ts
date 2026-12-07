import {sqliteTable,text,integer,index} from 'drizzle-orm/sqlite-core';
export const state=sqliteTable('engine_state',{key:text('key').primaryKey(),payload:text('payload').notNull(),updated:integer('updated_ms').notNull()});
export const jobs=sqliteTable('calculation_jobs',{id:text('id').primaryKey(),status:text('status').notNull(),request:text('request').notNull(),payload:text('payload').notNull(),created:integer('created_ms').notNull(),updated:integer('updated_ms').notNull()},(t)=>[index('job_status_created').on(t.status,t.created)]);
