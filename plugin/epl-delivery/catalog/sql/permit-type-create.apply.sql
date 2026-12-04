-- permit-type-create: a permit type with its work classes, contact types and role security.
-- Shape: the proven fence permit case type (CSProServices changes/2026-11-03-fence-5), with the ids, the author and every
-- link as parameters. The permit type copies the settings the spec does not hold from an existing permit type found by
-- name (the proof of concept did the same from Sign). A work class is reused when one of that name exists and created
-- when it does not. Each work class links a workflow, fee template and layout that a catalog operation created, by id.
-- Role security is added by the tool after this script, through the application's own procedure.
-- Contact types are added as optional: the spec holds no required flag for them.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52821, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @PermitTypeId OR NAME = @Name OR PERMITPREFIX = @Prefix)
    THROW 52822, 'A permit type with this id, name or prefix already exists - nothing applied', 1;
IF (SELECT COUNT(*) FROM PMPERMITTYPE WHERE NAME = @CloneFrom) <> 1
    THROW 52823, 'The permit type to copy settings from is missing or ambiguous', 1;
IF (@DefaultStatus <> '' AND (SELECT COUNT(*) FROM PMPERMITSTATUS WHERE NAME = @DefaultStatus) <> 1)
   OR (@DefaultOnlineStatus <> '' AND (SELECT COUNT(*) FROM PMPERMITSTATUS WHERE NAME = @DefaultOnlineStatus) <> 1)
    THROW 52824, 'A default permit status named in the item is missing or ambiguous', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@WorkClasses) WITH (WorkflowId char(36) '$.workflow_id') j
           WHERE NOT EXISTS (SELECT 1 FROM WFTEMPLATE w WHERE w.WFTEMPLATEID = j.WorkflowId))
    THROW 52825, 'A linked workflow template does not exist; apply the workflow first', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@WorkClasses) WITH (FeeTemplateId char(36) '$.fee_template_id') j
           WHERE j.FeeTemplateId <> '' AND NOT EXISTS (SELECT 1 FROM CAFEETEMPLATE f WHERE f.CAFEETEMPLATEID = j.FeeTemplateId))
    THROW 52826, 'A linked fee template does not exist; apply the fee template first', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@WorkClasses) WITH (LayoutId char(36) '$.layout_id', OnlineLayoutId char(36) '$.online_layout_id') j
           WHERE (j.LayoutId <> '' AND NOT EXISTS (SELECT 1 FROM CUSTOMFIELDLAYOUT l WHERE l.GCUSTOMFIELDLAYOUTS = j.LayoutId))
              OR (j.OnlineLayoutId <> '' AND NOT EXISTS (SELECT 1 FROM CUSTOMFIELDLAYOUT l WHERE l.GCUSTOMFIELDLAYOUTS = j.OnlineLayoutId)))
    THROW 52827, 'A linked custom field layout does not exist; apply the layout first', 1;
IF EXISTS (
    SELECT 1
    FROM OPENJSON(@Contacts) WITH (ContactType nvarchar(50) '$.contact_type') j
    LEFT JOIN LANDMANAGEMENTCONTACTTYPE ct ON ct.NAME = j.ContactType
    GROUP BY j.ContactType
    HAVING COUNT(DISTINCT ct.LANDMANAGEMENTCONTACTTYPEID) <> 1)
    THROW 52828, 'A contact type named in the item is missing or ambiguous', 1;
IF EXISTS (
    SELECT 1
    FROM OPENJSON(@WorkClasses) WITH (Name nvarchar(50) '$.name') j
    JOIN PMPERMITWORKCLASS w ON w.NAME = j.Name
    GROUP BY j.Name
    HAVING COUNT(*) > 1)
    THROW 52829, 'A work class name matches more than one existing work class', 1;
IF EXISTS (SELECT 1 FROM PMPERMITWORKCLASS WHERE PMPERMITWORKCLASSID IN
               (SELECT j.Id FROM OPENJSON(@WorkClasses) WITH (Id char(36) '$.id') j))
   OR EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE PMPERMITTYPEWORKCLASSID IN
               (SELECT j.LinkId FROM OPENJSON(@WorkClasses) WITH (LinkId char(36) '$.link_id') j))
   OR EXISTS (SELECT 1 FROM PMCONTACTTYPEREF WHERE CONTACTTYPEEXTID IN
               (SELECT j.Id FROM OPENJSON(@Contacts) WITH (Id char(36) '$.id') j))
    THROW 52830, 'A new id is already in use', 1;

-- 1. Permit type: the settings of the permit type named in CloneFrom, then the values the item holds
INSERT INTO PMPERMITTYPE (PMPERMITTYPEID, PMPERMITTYPEGROUPID, NAME, PMPERMITGROUPID, DAYSUNTILEXPIRE, ACTIVE, UNLIMITED,
    PERMITPREFIX, AUTONUMBER, LASTNUMBER, REPORTNAME, COREPORTNAME, COCREPORTNAME, PERMITCARDREPORTNAME,
    ALLOWINTERNETSUBMISSION, COPREFIX, REQUIREDPLPLANTYPEID, PLANCOMPLETIONBEFOREISSUE, PLANCOMPLETIONBEFORECO, COMMERCIAL,
    RESIDENTIAL, DAYSUNTILEXPIREFROMLASTINSPECT, ALLOWISSUEOPENINVOICE, ALLOWISSUEUNSATISFIEDCONDITION,
    SCHEDULEINSPECTWITHOUTISSUED, SCHEDULEINSPECTWITHOPENINVOICE, NOTIFYUSERPERMITONPARCEL, DEFAULTPMPERMITSTATUSID,
    TABLENAME, FRIENDLYNAME, VALUATION, SQUAREFEET, DEFAULTWEBPMPERMITSTATUSID, USEPREFIXASSUFFIX, VALIDATESAGSTCERT,
    VALIDATESAGSTPROFILE, ALLOWOBJECTASSOCIATION, USECASETYPENUMBERING, PMPERMITCERTIFICATETYPEID,
    PMPERMITTYPECSSUPLOADSETTINGTYPEID, ASSIGNEDUSER, LASTCHANGEDBY, LASTCHANGEDON, ROWVERSION,
    PMPERMITTYPEFILESRESUBMITTYPEID, ALLOWRESUBMISSIONADDITIONALFILES, REQUIREVALUATION, AUTOCREATEFOWHENCOISSUED)
SELECT @PermitTypeId, src.PMPERMITTYPEGROUPID, @Name, src.PMPERMITGROUPID,
    CASE WHEN @Days < 0 THEN 0 ELSE @Days END, src.ACTIVE, CASE WHEN @Days < 0 THEN 1 ELSE 0 END,
    @Prefix, src.AUTONUMBER, 0, src.REPORTNAME, src.COREPORTNAME, src.COCREPORTNAME, src.PERMITCARDREPORTNAME,
    @Online, src.COPREFIX, src.REQUIREDPLPLANTYPEID, src.PLANCOMPLETIONBEFOREISSUE, src.PLANCOMPLETIONBEFORECO,
    src.COMMERCIAL, src.RESIDENTIAL, @DaysFromInspection, src.ALLOWISSUEOPENINVOICE, src.ALLOWISSUEUNSATISFIEDCONDITION,
    src.SCHEDULEINSPECTWITHOUTISSUED, src.SCHEDULEINSPECTWITHOPENINVOICE, src.NOTIFYUSERPERMITONPARCEL,
    CASE WHEN @DefaultStatus = '' THEN src.DEFAULTPMPERMITSTATUSID
         ELSE (SELECT s.PMPERMITSTATUSID FROM PMPERMITSTATUS s WHERE s.NAME = @DefaultStatus) END,
    src.TABLENAME, CASE WHEN @FriendlyName = '' THEN src.FRIENDLYNAME ELSE @FriendlyName END, src.VALUATION, src.SQUAREFEET,
    CASE WHEN @DefaultOnlineStatus = '' THEN src.DEFAULTWEBPMPERMITSTATUSID
         ELSE (SELECT s.PMPERMITSTATUSID FROM PMPERMITSTATUS s WHERE s.NAME = @DefaultOnlineStatus) END,
    src.USEPREFIXASSUFFIX, src.VALIDATESAGSTCERT, src.VALIDATESAGSTPROFILE, src.ALLOWOBJECTASSOCIATION,
    src.USECASETYPENUMBERING, src.PMPERMITCERTIFICATETYPEID, src.PMPERMITTYPECSSUPLOADSETTINGTYPEID, src.ASSIGNEDUSER,
    @ChangedBy, GETDATE(), 1, src.PMPERMITTYPEFILESRESUBMITTYPEID, src.ALLOWRESUBMISSIONADDITIONALFILES,
    src.REQUIREVALUATION, src.AUTOCREATEFOWHENCOISSUED
FROM PMPERMITTYPE src WHERE src.NAME = @CloneFrom;

-- 2. Work classes: only the ones that do not exist yet (a work class is shared by name across permit types)
INSERT INTO PMPERMITWORKCLASS (PMPERMITWORKCLASSID, NAME, DESCRIPTION, LASTCHANGEDBY, LASTCHANGEDON, ROWVERSION)
SELECT j.Id, j.Name, NULLIF(j.Description, ''), @ChangedBy, GETDATE(), 1
FROM OPENJSON(@WorkClasses) WITH (Id char(36) '$.id', Name nvarchar(50) '$.name',
                                  Description nvarchar(500) '$.description') j
WHERE NOT EXISTS (SELECT 1 FROM PMPERMITWORKCLASS w WHERE w.NAME = j.Name);

-- 3. The permit type and work class links, each on the workflow, fee template and layouts created for it
INSERT INTO PMPERMITTYPEWORKCLASS (PMPERMITTYPEWORKCLASSID, PMPERMITTYPEID, PMPERMITWORKCLASSID, WFTEMPLATEID,
    CUSTOMFIELDLAYOUTID, CAFEETEMPLATEID, ONLINECUSTOMFIELDLAYOUTID, INTERNETFLAG, PMPERMITCAPAPPLICATIONTYPEID,
    ISCAPADDRESSREQUIRED, RENEWALFEETEMPLATEID, PLREVIEWITEMCAPVISIBILITYID, FILESETID, REQUIREALLCERTTYPE,
    DEFAULTCASEASSIGNEDTO, VALIDATECERTIFICATIONSFORALLCONTACTS, VALIDATEPROFLICENSESFORALLCONTACTS, ISACTIVE)
SELECT j.LinkId, @PermitTypeId, w.PMPERMITWORKCLASSID, j.WorkflowId, NULLIF(j.LayoutId, ''), NULLIF(j.FeeTemplateId, ''),
    NULLIF(j.OnlineLayoutId, ''), j.Internet, j.CapApplicationType, j.AddressRequired, NULL, 1, NULL, 0, NULL, 0, 0, 1
FROM OPENJSON(@WorkClasses) WITH (LinkId char(36) '$.link_id', Name nvarchar(50) '$.name',
                                  WorkflowId char(36) '$.workflow_id', LayoutId char(36) '$.layout_id',
                                  FeeTemplateId char(36) '$.fee_template_id', OnlineLayoutId char(36) '$.online_layout_id',
                                  Internet int '$.internet', AddressRequired int '$.address_required',
                                  CapApplicationType int '$.cap_application_type') j
JOIN PMPERMITWORKCLASS w ON w.NAME = j.Name;

-- 4. Contact types on each link (OBJTYPEID = the link, OBJCLASSID = the work class), optional and not default online
INSERT INTO PMCONTACTTYPEREF (CONTACTTYPEEXTID, LANDMANAGEMENTCONTACTTYPEID, CONTACTTYPEGROUP, ISREQUIRED, OBJCLASSID,
    OBJTYPEID, OBJMODULEID, ISDEFAULTONLINECONTACTTYPE)
SELECT j.Id, ct.LANDMANAGEMENTCONTACTTYPEID, 0, 0, l.PMPERMITWORKCLASSID, l.PMPERMITTYPEWORKCLASSID, 0, 0
FROM OPENJSON(@Contacts) WITH (Id char(36) '$.id', LinkId char(36) '$.link_id', ContactType nvarchar(50) '$.contact_type') j
JOIN LANDMANAGEMENTCONTACTTYPE ct ON ct.NAME = j.ContactType
JOIN PMPERMITTYPEWORKCLASS l ON l.PMPERMITTYPEWORKCLASSID = j.LinkId;
