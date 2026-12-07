-- inspection-type-create: an inspection type with the rows the application writes when it saves one: its Inspection
-- workflow action (WFACTION type 6). Role security is added by the tool after this script, through the application's
-- own procedure (module record type 4, the inspection type).
-- Shape: an inspection type the setup API made on 2026-11-03 and one made in the Admin UI on 2026-12-07
-- (docs/evidence/phase-4/library-objects-scan.md). Only the stated settings differ between them, so every other
-- column is set here as in the API-made row. Blank text is an empty string, as the application saves it.
-- Group, department, the default status and the schedule type are looked up by name and must each match exactly one
-- row. The default status is Requested in the Permit Statuses set, as every permit inspection type in the sandbox has.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52891, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM IMINSPECTIONTYPE WHERE IMINSPECTIONTYPEID = @InspectionTypeId OR NAME = @Name)
    THROW 52892, 'An inspection type with this id or name already exists - nothing applied', 1;
IF EXISTS (SELECT 1 FROM WFACTION WHERE WFACTIONID = @ActionId)
    THROW 52893, 'A new id is already in use', 1;
IF (SELECT COUNT(*) FROM IMINSPECTIONTYPEGROUP WHERE NAME = @GroupName) <> 1
    THROW 52894, 'The inspection type group is missing or matches more than one - nothing applied', 1;
IF (SELECT COUNT(*) FROM DEPARTMENT WHERE NAME = @DepartmentName) <> 1
    THROW 52895, 'The department is missing or matches more than one - nothing applied', 1;
IF (SELECT COUNT(*) FROM IMINSPECTIONSTATUS s
        WHERE s.STATUSNAME = 'Requested' AND s.IMINSPECTIONSTATUSENTITYID IN
              (SELECT e.IMINSPECTIONSTATUSENTITYID FROM IMINSPECTIONSTATUSENTITY e WHERE e.NAME = 'Permit Statuses')) <> 1
    THROW 52896, 'The default status Requested in the Permit Statuses set is missing or ambiguous', 1;
IF (SELECT COUNT(*) FROM IMINSPECTIONSCHEDULETYPE WHERE NAME = 'Date Only') <> 1
    THROW 52897, 'The schedule type Date Only is missing or ambiguous', 1;

-- 1. The inspection type
INSERT INTO IMINSPECTIONTYPE (IMINSPECTIONTYPEID, IMINSPECTIONTYPEGROUPID, DEPARTMENTID, NAME, DESCRIPTION,
    IVRNUMBER, ESTIMATEDMINUTES, PRIORITYNUMBER, IMINSPECTIONSTATUSID, PREFIX, MOBILEGOVDEFAULTRPTID, EXTEND_DATE,
    IMINSPECTIONSCHEDULETYPEID, IMINSPECTIONGISASSIGNMENTID, COPYCHECKLISTINFO, ISLIMITEXEMPT, REINSPECTWAITTIME,
    ENTITYPROPERTY, PROPERTYFRIENDLYNAME, IMINSPECTIONLINKID, ISNONCOMPLIANCETRACKED, ALLOWCAPNONCOMPLANCESUBMISSION,
    DESCRIPTION_SPANISH, ALLOWPUBLICREQUESTS, ISENABLETEMPERATURE, ISALLOWCODECASEFROMMOBILE, ISENABLERISK,
    IMINSPECTIONTYPEMODULEID, ISCOPYVIOLATION, REINSPECTIONASSIGNMENTID, ISUSECERSVIOLATIONLIBRARY,
    ISAVERAGEINSPECTIONSCORINGENABLE, ISENABLECOMPONENTS, ISALLOWINSPECTIONSCOREOVERRIDE, COMPONENTTITLE,
    ISUSECRITICALFLAGONSEVERITIESFORRATING, ISBETSENABLED, IMINSPECTIONLIMITTYPEID, ISCONSENTTOENTERSIGNATURE,
    LASTCHANGEDBY)
VALUES (@InspectionTypeId,
        (SELECT IMINSPECTIONTYPEGROUPID FROM IMINSPECTIONTYPEGROUP WHERE NAME = @GroupName),
        (SELECT DEPARTMENTID FROM DEPARTMENT WHERE NAME = @DepartmentName),
        @Name, @Description, '', 0, 0,
        (SELECT s.IMINSPECTIONSTATUSID FROM IMINSPECTIONSTATUS s
          WHERE s.STATUSNAME = 'Requested' AND s.IMINSPECTIONSTATUSENTITYID IN
                (SELECT e.IMINSPECTIONSTATUSENTITYID FROM IMINSPECTIONSTATUSENTITY e WHERE e.NAME = 'Permit Statuses')),
        '', '', 0,
        (SELECT IMINSPECTIONSCHEDULETYPEID FROM IMINSPECTIONSCHEDULETYPE WHERE NAME = 'Date Only'),
        1, 0, 0, 0, '', '', 0, 0, 0, '', 1, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, '', 0, 0, 1, 0, @ChangedBy);

-- 2. Its Inspection action, as the application creates it
INSERT INTO WFACTION (WFACTIONID, NAME, DESCRIPTION, WFACTIONTYPEID, PASSDESCRIPTION, FAILDESCRIPTION, ALLOWREDO,
    REDODESCRIPTION, DAYSTOCOMPLETE, IMINSPECTIONTYPEID, WORKFLOWCOMPLETETYPEID, COMPUTEFEEACTIONTYPEID, LASTCHANGEDBY)
VALUES (@ActionId, @Name, @Description, 6, 'Passed', 'Failed; No re-inspection', 1, 'Re-inspection', 0,
        @InspectionTypeId, 3, 0, @ChangedBy);
